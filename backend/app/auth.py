"""ClubCheck hesap sistemi: kayıt, e-posta doğrulama, giriş, şifre sıfırlama, hesap silme.

Tasarım kararları:
- Doğrulanmamış hesap diye bir şey yok: kayıt, kod girilene kadar yalnızca kısa ömürlü "flows"
  tablosunda durur. Kullanıcı satırı doğrulamadan sonra oluşur.
- Kod, kaydı başlatan tarayıcının flow_id'sine bağlıdır. Başkasının başlattığı kaydın kodu
  kendi formunuza girilirse geçmez; böylece yabancı bir şifre sizin e-postanıza bağlanamaz.
- Şifre, oturum anahtarı ve kodların kendisi saklanmaz, yalnızca özetleri saklanır.
- Bir e-postanın kayıtlı olup olmadığı API yanıtlarından anlaşılmaz.
"""

import hashlib
import hmac
import logging
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import time
from contextlib import contextmanager
from email.message import EmailMessage

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

DB_PATH = os.getenv("AUTH_DB_PATH", "clubcheck.db")
COOKIE_NAME = "clubcheck_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"  # HTTPS'te true yapın

# Yalnızca bu alan adlarıyla kayıt olunur (virgülle ayrılır)
ALLOWED_EMAIL_DOMAINS = [
    d.strip().lower().lstrip("@")
    for d in (os.getenv("ALLOWED_EMAIL_DOMAINS", "").strip() or "agu.edu.tr").split(",") if d.strip()
]

# SMTP_USER doluysa gerçek e-posta (varsayılan Gmail), boşsa yerel posta kutusu (Mailpit)
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
SMTP_HOST = os.getenv("SMTP_HOST", "").strip() or ("smtp.gmail.com" if SMTP_USER else "mailpit")
SMTP_PORT = int(os.getenv("SMTP_PORT", "").strip() or (587 if SMTP_USER else 1025))
if SMTP_HOST == "smtp.gmail.com":
    SMTP_PASSWORD = SMTP_PASSWORD.replace(" ", "")  # Google şifreyi boşluklu gösterir
SMTP_FROM = os.getenv("SMTP_FROM", "").strip() or SMTP_USER or "clubcheck@example.com"

SESSION_TTL = 7 * 24 * 3600
CODE_TTL = 10 * 60
CODE_ATTEMPTS = 5
RESEND_COOLDOWN = 60
HOUR = 3600
# (en fazla deneme, saniye cinsinden pencere)
LOGIN_PER_EMAIL = (5, 15 * 60)
LOGIN_PER_IP = (50, 15 * 60)
MAIL_PER_EMAIL = (5, HOUR)
MAIL_PER_IP = (30, HOUR)

BAD_LOGIN = (
    "E-posta veya şifre hatalı. Kayıt olup e-postanıza gelen kodu girmediyseniz yeniden kayıt olun."
)
BAD_CODE = "Kod hatalı veya süresi dolmuş. Yeni kod isteyebilirsiniz."

log = logging.getLogger("uvicorn.error")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS flows (
    id_hash TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    email TEXT NOT NULL,
    password_hash TEXT,
    code_hash TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    sent_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rate_events (key TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS rate_events_key ON rate_events (key, at);
"""


@contextmanager
def db():
    """Tek işlem (transaction): hata olursa hepsi geri alınır."""
    con = sqlite3.connect(DB_PATH, timeout=10, isolation_level=None)
    try:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA secure_delete = ON")  # silinen hesap diskte iz bırakmasın
        con.execute("BEGIN IMMEDIATE")
        try:
            yield con
        except BaseException:
            con.execute("ROLLBACK")
            raise
        con.execute("COMMIT")
    finally:
        con.close()


def init_db() -> None:
    con = sqlite3.connect(DB_PATH)
    try:
        con.executescript(SCHEMA)
    finally:
        con.close()


init_db()


# ---------- Özetler ----------
def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hash_code(flow_id: str, code: str) -> str:
    return hmac.new(flow_id.encode(), code.encode(), hashlib.sha256).hexdigest()


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}${_scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)).hex(), digest)


# Kayıtlı olmayan e-postada da aynı süre harcansın diye
DUMMY_HASH = hash_password(secrets.token_hex(16))


# ---------- Deneme sınırı ----------
def client_ip(request: Request) -> str:
    # X-Real-IP'yi nginx yazar (frontend/nginx.conf)
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "?")


def hit(*limits: tuple[str, tuple[int, int]]) -> None:
    """Her anahtar için bir deneme kaydet; sınır aşıldıysa 429 döndür."""
    now = time.time()
    with db() as con:
        con.execute("DELETE FROM rate_events WHERE at < ?", (now - HOUR,))
        for key, (maximum, window) in limits:
            count, oldest = con.execute(
                "SELECT COUNT(*), MIN(at) FROM rate_events WHERE key = ? AND at > ?",
                (sha(key), now - window),
            ).fetchone()
            if count >= maximum:
                wait = max(1, int(oldest + window - now))
                raise HTTPException(
                    429,
                    f"Çok fazla deneme yapıldı. Yaklaşık {wait // 60 + 1} dakika sonra tekrar deneyin.",
                    headers={"Retry-After": str(wait)},
                )
        con.executemany(
            "INSERT INTO rate_events VALUES (?, ?)", [(sha(key), now) for key, _ in limits]
        )


# ---------- E-posta ----------
def send_mail(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = f"ClubCheck <{SMTP_FROM}>", to, subject
    msg.set_content(body)
    tls = ssl.create_default_context()  # sunucu sertifikasını doğrular
    if SMTP_PORT == 465:
        connection = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15, context=tls)
    else:
        connection = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15)
    with connection as smtp:
        if SMTP_USER:
            if SMTP_PORT != 465:
                smtp.starttls(context=tls)
            smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(msg)


def flow_mail(kind: str, exists: bool, code: str) -> tuple[str, str] | None:
    ignore = "\n\nBu isteği siz yapmadıysanız bu e-postayı yok sayabilirsiniz. Kodu kimseyle paylaşmayın."
    if kind == "register" and exists:
        return (
            "ClubCheck hesabınız zaten var",
            "Bu e-posta adresiyle yeniden kayıt olunmaya çalışıldı, ancak zaten bir hesabınız var.\n"
            "Giriş yapabilir veya giriş ekranındaki \"Şifremi unuttum\" bağlantısını kullanabilirsiniz."
            "\n\nBu isteği siz yapmadıysanız bir şey yapmanız gerekmez.",
        )
    if kind == "register":
        return (
            "ClubCheck doğrulama kodunuz",
            f"Doğrulama kodunuz: {code}\n\nKod {CODE_TTL // 60} dakika geçerlidir.{ignore}",
        )
    if exists:
        return (
            "ClubCheck şifre sıfırlama kodunuz",
            f"Şifre sıfırlama kodunuz: {code}\n\nKod {CODE_TTL // 60} dakika geçerlidir.{ignore}",
        )
    return None  # kayıtlı olmayan adrese sıfırlama e-postası gitmez


def deliver(kind: str, email: str, code: str) -> None:
    with db() as con:
        exists = find_user(con, email) is not None
    mail = flow_mail(kind, exists, code)
    if not mail:
        return
    try:
        send_mail(email, *mail)
    except (OSError, smtplib.SMTPException) as exc:
        # Adresi günlüğe yazma
        log.error("auth: e-posta gönderilemedi (%s)", exc.__class__.__name__)
        raise HTTPException(502, "Doğrulama e-postası gönderilemedi. Biraz sonra tekrar deneyin.")


def deliver_quietly(kind: str, email: str, code: str) -> None:
    try:
        deliver(kind, email, code)
    except HTTPException:
        pass  # günlüğe yazıldı; yanıt zaten gönderildi


# ---------- Ortak işlemler ----------
def find_user(con: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()


def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def start_flow(kind: str, email: str, password_hash: str | None) -> tuple[str, str]:
    flow_id, code, now = secrets.token_urlsafe(32), new_code(), time.time()
    with db() as con:
        con.execute("DELETE FROM flows WHERE expires_at < ?", (now,))
        con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
        con.execute(
            "INSERT INTO flows VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
            (sha(flow_id), kind, email, password_hash, hash_code(flow_id, code), now, now + CODE_TTL),
        )
    return flow_id, code


def redeem_flow(flow_id: str, kind: str, code: str) -> sqlite3.Row:
    """Kodu kontrol et. Her deneme, doğru olsa da olmasa da sayılır ve kalıcıdır."""
    with db() as con:
        row = con.execute(
            "UPDATE flows SET attempts = attempts + 1 "
            "WHERE id_hash = ? AND kind = ? AND attempts < ? AND expires_at > ? RETURNING *",
            (sha(flow_id), kind, CODE_ATTEMPTS, time.time()),
        ).fetchone()
        ok = row is not None and hmac.compare_digest(row["code_hash"], hash_code(flow_id, code))
        if ok:
            con.execute("DELETE FROM flows WHERE id_hash = ?", (row["id_hash"],))
    if not ok:
        raise HTTPException(400, BAD_CODE)
    return row


def create_session(con: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    con.execute("INSERT INTO sessions VALUES (?, ?, ?)", (sha(token), user_id, time.time() + SESSION_TTL))
    return token


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_TTL, httponly=True, samesite="strict", secure=COOKIE_SECURE
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="strict", secure=COOKIE_SECURE)


def require_user(request: Request) -> dict:
    """Giriş gerektiren uç noktalar bunu Depends ile kullanır."""
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with db() as con:
            row = con.execute(
                "SELECT users.id, users.email FROM sessions JOIN users ON users.id = sessions.user_id "
                "WHERE token_hash = ? AND expires_at > ?",
                (sha(token), time.time()),
            ).fetchone()
        if row:
            return dict(row)
    raise HTTPException(401, "Bu işlem için giriş yapmanız gerekiyor.")


# ---------- İstek modelleri ----------
EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")


class EmailIn(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("Geçerli bir e-posta adresi yazın")
        return value


class LoginIn(EmailIn):
    password: str = Field(min_length=1, max_length=128)


class RegisterIn(EmailIn):
    password: str = Field(min_length=10, max_length=128)
    notice_read: bool

    @field_validator("notice_read")
    @classmethod
    def must_read(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Aydınlatma metnini okuduğunuzu işaretleyin")
        return value


class FlowIn(BaseModel):
    flow_id: str = Field(min_length=20, max_length=100)


class CodeIn(FlowIn):
    code: str = Field(pattern=r"^[0-9]{6}$")


class ResetIn(CodeIn):
    password: str = Field(min_length=10, max_length=128)


class DeleteIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)


# ---------- Uç noktalar ----------
router = APIRouter(prefix="/api/auth")


def mail_limits(request: Request, email: str) -> None:
    hit((f"mail:{email}", MAIL_PER_EMAIL), (f"mail-ip:{client_ip(request)}", MAIL_PER_IP))


@router.post("/register", status_code=202)
def register(req: RegisterIn, request: Request):
    if req.email.rsplit("@", 1)[1] not in ALLOWED_EMAIL_DOMAINS:
        raise HTTPException(400, "Yalnızca @" + " veya @".join(ALLOWED_EMAIL_DOMAINS) + " adresiyle kayıt olabilirsiniz.")
    mail_limits(request, req.email)
    flow_id, code = start_flow("register", req.email, hash_password(req.password))
    deliver("register", req.email, code)
    return {"flow_id": flow_id, "expires_in": CODE_TTL}


@router.post("/verify")
def verify(req: CodeIn, response: Response):
    flow = redeem_flow(req.flow_id, "register", req.code)
    with db() as con:
        if find_user(con, flow["email"]):
            raise HTTPException(400, BAD_CODE)
        user_id = con.execute(
            "INSERT INTO users (email, password_hash, created_at) VALUES (?, ?, ?)",
            (flow["email"], flow["password_hash"], time.time()),
        ).lastrowid
        token = create_session(con, user_id)
    set_cookie(response, token)
    log.info("auth: hesap doğrulandı user=%s", user_id)
    return {"id": user_id, "email": flow["email"]}


@router.post("/resend", status_code=202)
def resend(req: FlowIn, request: Request, background: BackgroundTasks):
    now, code = time.time(), new_code()
    with db() as con:
        flow = con.execute(
            "SELECT * FROM flows WHERE id_hash = ? AND expires_at > ?", (sha(req.flow_id), now)
        ).fetchone()
    if not flow:
        raise HTTPException(400, "Bu isteğin süresi dolmuş. Baştan başlayın.")
    wait = int(flow["sent_at"] + RESEND_COOLDOWN - now)
    if wait > 0:
        raise HTTPException(429, f"Yeni kod için {wait} saniye bekleyin.", headers={"Retry-After": str(wait)})
    mail_limits(request, flow["email"])
    with db() as con:
        con.execute(
            "UPDATE flows SET code_hash = ?, attempts = 0, sent_at = ?, expires_at = ? WHERE id_hash = ?",
            (hash_code(req.flow_id, code), now, now + CODE_TTL, flow["id_hash"]),
        )
    background.add_task(deliver_quietly, flow["kind"], flow["email"], code)
    return {"expires_in": CODE_TTL}


@router.post("/login")
def login(req: LoginIn, request: Request, response: Response):
    email_key = f"login:{req.email}"
    hit((email_key, LOGIN_PER_EMAIL), (f"login-ip:{client_ip(request)}", LOGIN_PER_IP))
    with db() as con:
        user = find_user(con, req.email)
    ok = check_password(req.password, user["password_hash"] if user else DUMMY_HASH)
    if not (user and ok):
        log.warning("auth: başarısız giriş")
        raise HTTPException(401, BAD_LOGIN)
    with db() as con:
        con.execute("DELETE FROM rate_events WHERE key = ?", (sha(email_key),))
        token = create_session(con, user["id"])
    set_cookie(response, token)
    log.info("auth: giriş user=%s", user["id"])
    return {"id": user["id"], "email": user["email"]}


@router.post("/forgot", status_code=202)
def forgot(req: EmailIn, request: Request, background: BackgroundTasks):
    mail_limits(request, req.email)
    flow_id, code = start_flow("reset", req.email, None)
    # Arka planda: gönderim süresi adresin kayıtlı olduğunu ele vermesin
    background.add_task(deliver_quietly, "reset", req.email, code)
    return {"flow_id": flow_id, "expires_in": CODE_TTL}


@router.post("/reset")
def reset(req: ResetIn, response: Response):
    flow = redeem_flow(req.flow_id, "reset", req.code)
    password_hash = hash_password(req.password)
    with db() as con:
        user = find_user(con, flow["email"])
        if not user:
            raise HTTPException(400, BAD_CODE)
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user["id"]))
        con.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))  # her yerden çıkış
        con.execute("DELETE FROM rate_events WHERE key = ?", (sha(f"login:{user['email']}"),))
        token = create_session(con, user["id"])
    set_cookie(response, token)
    log.info("auth: şifre sıfırlandı user=%s", user["id"])
    return {"id": user["id"], "email": user["email"]}


@router.get("/me")
def me(user: dict = Depends(require_user)):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with db() as con:
            con.execute("DELETE FROM sessions WHERE token_hash = ?", (sha(token),))
    clear_cookie(response)


@router.post("/delete-account", status_code=204)
def delete_account(req: DeleteIn, response: Response, user: dict = Depends(require_user)):
    hit((f"delete:{user['id']}", LOGIN_PER_EMAIL))
    with db() as con:
        row = find_user(con, user["email"])
    if not row or not check_password(req.password, row["password_hash"]):
        raise HTTPException(403, "Şifre hatalı. Hesap silinmedi.")
    with db() as con:
        con.execute("DELETE FROM flows WHERE email = ?", (user["email"],))
        con.execute("DELETE FROM users WHERE id = ?", (user["id"],))  # oturumlar da silinir (CASCADE)
    clear_cookie(response)
    log.info("auth: hesap silindi user=%s", user["id"])
