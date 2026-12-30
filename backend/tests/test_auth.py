"""Giriş sistemi testleri. E-posta gönderilmez, n8n ve Gemini çağrılmaz."""

import re
import sqlite3
import time

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as m
from app import auth, plan_check

EMAIL, PASSWORD, NEW_PASSWORD = "baskan@agu.edu.tr", "cok-gizli-sifre", "yepyeni-bir-sifre"
PDF = ("plan.pdf", b"%PDF-1.4 deneme", "application/pdf")


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    with auth.db() as con:
        for table in ("sessions", "users", "flows", "rate_events"):
            con.execute(f"DELETE FROM {table}")
    sent = []
    monkeypatch.setattr(auth, "send_mail", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


@pytest.fixture
def client():
    return TestClient(m.app)


def code_in(outbox):
    return re.search(r"kodunuz: (\d{6})", outbox[-1][2]).group(1)


def wrong(code):
    return f"{(int(code) + 1) % 1_000_000:06d}"


def start(client, email=EMAIL, password=PASSWORD):
    res = client.post("/api/auth/register", json={"email": email, "password": password, "notice_read": True})
    assert res.status_code == 202, res.text
    return res.json()["flow_id"]


def signup(client, outbox, email=EMAIL):
    flow = start(client, email)
    res = client.post("/api/auth/verify", json={"flow_id": flow, "code": code_in(outbox)})
    assert res.status_code == 200, res.text


def login(client, password=PASSWORD, email=EMAIL):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def expire(table):
    with auth.db() as con:
        con.execute(f"UPDATE {table} SET expires_at = ?", (time.time() - 1,))


def rows(sql):
    con = sqlite3.connect(auth.DB_PATH)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


# ---------- Kayıt ve doğrulama ----------
def test_register_verify_login_logout(client, outbox):
    signup(client, outbox, "  Baskan@AGU.edu.tr ")
    assert outbox[0][0] == EMAIL
    assert client.get("/api/auth/me").json()["email"] == EMAIL
    old_token = client.cookies[auth.COOKIE_NAME]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    # Çıkıştan sonra kopyalanmış eski çerez de geçmez
    assert TestClient(m.app, cookies={auth.COOKIE_NAME: old_token}).get("/api/auth/me").status_code == 401
    assert login(client).status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_unverified_account_cannot_login(client):
    start(client)
    assert login(client).status_code == 401
    assert rows("SELECT * FROM users") == []


@pytest.mark.parametrize("change", [
    {"email": "gecersiz"}, {"email": "a@b.com\nBcc: x@y.com"}, {"password": "kisa"},
    {"password": "a" * 129}, {"notice_read": False},
])
def test_register_rejects_bad_input(client, outbox, change):
    body = {"email": EMAIL, "password": PASSWORD, "notice_read": True} | change
    assert client.post("/api/auth/register", json=body).status_code == 422
    assert outbox == []


@pytest.mark.parametrize("email", [
    "a@gmail.com", "a@agu.edu.tr.kotu.com", "a@kotuagu.edu.tr", "a@alt.agu.edu.tr", "a@edu.tr",
])
def test_only_agu_addresses_can_register(client, outbox, email):
    res = client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "notice_read": True})
    assert res.status_code == 400 and "@agu.edu.tr" in res.json()["detail"]
    assert outbox == [] and rows("SELECT * FROM flows") == []


def test_wrong_code_then_correct(client, outbox):
    flow = start(client)
    code = code_in(outbox)
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": wrong(code)}).status_code == 400
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": code}).status_code == 200
    # Kod tek kullanımlık
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": code}).status_code == 400


def test_code_locked_after_five_attempts(client, outbox):
    flow = start(client)
    code = code_in(outbox)
    for _ in range(auth.CODE_ATTEMPTS):
        assert client.post("/api/auth/verify", json={"flow_id": flow, "code": wrong(code)}).status_code == 400
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": code}).status_code == 400


def test_expired_code(client, outbox):
    flow = start(client)
    expire("flows")
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": code_in(outbox)}).status_code == 400


def test_code_only_works_in_the_flow_that_requested_it(client, outbox):
    """Saldırgan kurbanın adresiyle kayıt başlatırsa, onun kodu kurbanın formunda geçmez."""
    start(client, password="saldirganin-sifresi")
    attacker_code = code_in(outbox)
    victim_flow = start(client)
    if attacker_code == code_in(outbox):
        pytest.skip("kodlar rastgele çakıştı")
    assert client.post("/api/auth/verify", json={"flow_id": victim_flow, "code": attacker_code}).status_code == 400


def test_resend_cooldown_and_new_code(client, outbox):
    flow = start(client)
    old = code_in(outbox)
    assert client.post("/api/auth/resend", json={"flow_id": flow}).status_code == 429
    with auth.db() as con:
        con.execute("UPDATE flows SET sent_at = sent_at - 61")
    assert client.post("/api/auth/resend", json={"flow_id": flow}).status_code == 202
    new = code_in(outbox)
    if old != new:
        assert client.post("/api/auth/verify", json={"flow_id": flow, "code": old}).status_code == 400
    assert client.post("/api/auth/verify", json={"flow_id": flow, "code": new}).status_code == 200


def test_mail_failure_is_reported(client, monkeypatch):
    def fail(*_):
        raise ConnectionRefusedError
    monkeypatch.setattr(auth, "send_mail", fail)
    res = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD, "notice_read": True})
    assert res.status_code == 502


# ---------- Hesabın varlığını ele vermeme ----------
def test_existing_email_is_not_revealed(client, outbox):
    signup(client, outbox)
    other = TestClient(m.app)
    start(other, password="baska-bir-sifre")  # yanıt yeni kayıtla aynı: 202 + flow_id
    assert "zaten" in outbox[-1][1] and not re.search(r"\d{6}", outbox[-1][2])
    assert login(other, "baska-bir-sifre").status_code == 401
    unknown = login(other, email="yok@example.com")
    assert unknown.status_code == 401 and unknown.json() == login(other, "yanlis-sifre").json()


def test_forgot_unknown_email_same_response_no_mail(client, outbox):
    res = client.post("/api/auth/forgot", json={"email": "yok@example.com"})
    assert res.status_code == 202 and set(res.json()) == {"flow_id", "expires_in"}
    assert outbox == []


# ---------- Şifre sıfırlama ----------
def test_reset_password_ends_other_sessions(client, outbox):
    signup(client, outbox)
    other = TestClient(m.app)
    flow = other.post("/api/auth/forgot", json={"email": EMAIL}).json()["flow_id"]
    body = {"flow_id": flow, "code": code_in(outbox), "password": NEW_PASSWORD}
    # Sıfırlama kodu kayıt doğrulamada kullanılamaz
    assert other.post("/api/auth/verify", json=body).status_code == 400
    assert other.post("/api/auth/reset", json=body).status_code == 200
    assert other.get("/api/auth/me").status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert login(client).status_code == 401
    assert login(client, NEW_PASSWORD).status_code == 200


# ---------- Deneme sınırı ----------
def test_login_rate_limit(client, outbox):
    signup(client, outbox)
    for _ in range(auth.LOGIN_PER_EMAIL[0]):
        assert login(client, "yanlis-sifre").status_code == 401
    res = login(client)  # doğru şifre bile süre dolana kadar geçmez
    assert res.status_code == 429 and int(res.headers["retry-after"]) > 0
    with auth.db() as con:
        con.execute("UPDATE rate_events SET at = at - 901")
    assert login(client).status_code == 200


def test_mail_rate_limit(client, outbox):
    for _ in range(auth.MAIL_PER_EMAIL[0]):
        start(client)
    res = client.post("/api/auth/register", json={"email": EMAIL, "password": PASSWORD, "notice_read": True})
    assert res.status_code == 429 and len(outbox) == auth.MAIL_PER_EMAIL[0]


# ---------- Oturum ve erişim ----------
def test_protected_endpoints_need_login(client, monkeypatch):
    called = []
    monkeypatch.setattr(httpx.AsyncClient, "post", lambda *a, **k: called.append(a))
    assert client.post("/api/chat", json={"message": "soru"}).status_code == 401
    assert client.post("/api/check-plan", files={"file": PDF}).status_code == 401
    assert client.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 401
    assert called == []


def test_expired_session(client, outbox):
    signup(client, outbox)
    expire("sessions")
    assert client.get("/api/auth/me").status_code == 401


def test_cookie_flags(client, outbox):
    signup(client, outbox)
    cookie = login(client).headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_foreign_origin_rejected(client, outbox):
    signup(client, outbox)
    evil, own = {"Origin": "http://kotu.example"}, {"Origin": "http://localhost:8080"}
    assert client.post("/api/auth/logout", headers=evil).status_code == 403
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout", headers=own).status_code == 204


# ---------- Hesap silme ve saklanan veri ----------
def test_delete_account(client, outbox):
    signup(client, outbox)
    assert client.post("/api/auth/delete-account", json={"password": "yanlis"}).status_code == 403
    assert client.post("/api/auth/delete-account", json={"password": PASSWORD}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert login(client).status_code == 401
    assert rows("SELECT * FROM users") == rows("SELECT * FROM sessions") == rows("SELECT * FROM flows") == []


def test_no_plain_secrets_in_database(client, outbox):
    signup(client, outbox)
    flow = client.post("/api/auth/forgot", json={"email": EMAIL}).json()["flow_id"]
    dump = str([rows(f"SELECT * FROM {t}") for t in ("users", "sessions", "flows", "rate_events")])
    for secret in (PASSWORD, client.cookies[auth.COOKIE_NAME], flow, f"'{code_in(outbox)}'"):
        assert secret not in dump


def test_live_eval_session_is_temporary(client):
    """live_eval.py'nin açtığı geçici hesap sohbete erişebilmeli ve iş bitince silinmeli."""
    from live_eval import eval_session

    with eval_session() as cookies:
        assert TestClient(m.app, cookies=cookies).get("/api/auth/me").status_code == 200
    assert rows("SELECT * FROM users") == rows("SELECT * FROM sessions") == []


# ---------- Plan kontrolünün n8n'e iletilmesi ----------
@pytest.fixture
def n8n(monkeypatch):
    state = {"response": httpx.Response(200, json={"status": "checked", "flags": []}), "calls": []}

    async def post(self, url, **kwargs):
        state["calls"].append((url, kwargs))
        if isinstance(state["response"], Exception):
            raise state["response"]
        return state["response"]

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(plan_check, "WEBHOOK_KEY", "gizli-anahtar")
    return state


def test_check_plan_forwards_pdf_and_fields(client, outbox, n8n):
    signup(client, outbox)
    res = client.post("/api/check-plan", files={"file": PDF}, data={"event_date": "2027-01-15"})
    assert res.status_code == 200 and res.json()["status"] == "checked"
    url, sent = n8n["calls"][0]
    assert url.endswith("/webhook/clubcheck")
    assert sent["files"]["file"] == PDF and sent["data"] == {"event_date": "2027-01-15"}
    assert sent["headers"] == {"X-ClubCheck-Key": "gizli-anahtar"}
    assert EMAIL not in str(sent)  # hesap bilgisi akışa gitmez


@pytest.mark.parametrize("response, code", [
    (httpx.Response(503, json={"status": "error", "message": "yoğun"}), 503),
    (httpx.Response(404, json={}), 502),
    (httpx.Response(403, text="no"), 502),
    (httpx.Response(200, text=""), 502),
    (httpx.ConnectError("x"), 502),
    (httpx.ReadTimeout("x"), 504),
])
def test_check_plan_n8n_failures(client, outbox, n8n, response, code):
    signup(client, outbox)
    n8n["response"] = response
    assert client.post("/api/check-plan", files={"file": PDF}).status_code == code


def test_check_plan_rejects_non_pdf_and_large(client, outbox, n8n):
    signup(client, outbox)
    big = ("b.pdf", b"%PDF-" + b"0" * plan_check.MAX_PDF_BYTES, "application/pdf")
    assert client.post("/api/check-plan", files={"file": ("a.pdf", b"MZ", "application/pdf")}).status_code == 415
    assert client.post("/api/check-plan", files={"file": big}).status_code == 413
    assert n8n["calls"] == []
