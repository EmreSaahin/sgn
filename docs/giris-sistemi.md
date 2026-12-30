# Giriş sistemi

Plan kontrolü ve Yönerge Asistanı yalnızca giriş yapmış kullanıcıya açıktır.

```
Tarayıcı (:8080) -> nginx -> /api/... -> backend (oturum kontrolü) -> n8n veya Gemini
```

| Dosya | İçerik |
|---|---|
| `backend/app/auth.py` | Kayıt, doğrulama, giriş, sıfırlama, çıkış, hesap silme |
| `backend/app/plan_check.py` | PDF'i oturum kontrolünden sonra n8n'e iletir |
| `backend/tests/test_auth.py` | Testler |
| `frontend/giris.html`, `giris.js`, `auth.css` | Giriş ekranları |
| `frontend/auth.js` | Ana sayfada oturum kontrolü ve hesap menüsü |
| `frontend/aydinlatma.html` | KVKK aydınlatma metni |
| `nginx.conf` | Arayüz ile API'yi aynı adreste sunar |

## Çalıştırma
`docker compose up -d --build`, sonra http://localhost:8080

## E-posta gönderimi
`.env` içinde `SMTP_USER` boşsa kodlar gerçekten gönderilmez, http://localhost:8025 adresindeki yerel posta kutusuna (Mailpit) düşer. Geliştirme ve internetsiz demo için yeterlidir.

Gerçek e-posta için kodları gönderecek bir **gönderici Gmail hesabı** gerekir (proje için yeni bir hesap açmak en temizi):
1. Hesapta 2 Adımlı Doğrulama'yı açın: https://myaccount.google.com/security
2. Uygulama şifresi oluşturun: https://myaccount.google.com/apppasswords (16 harf; normal Gmail şifresi çalışmaz)
3. `.env` dosyasına yazın: `SMTP_USER=hesap@gmail.com` ve `SMTP_PASSWORD=uygulama şifresi`
4. `docker compose up -d backend`

Uygulama şifresini kimseyle paylaşmayın, repoya koymayın. Başka bir servis için `SMTP_HOST` ve `SMTP_PORT` da yazılabilir. Bağlantı her zaman şifrelidir ve sunucu sertifikası doğrulanır.

## Kurallar
- Yalnızca `@agu.edu.tr` adresiyle kayıt olunur (`ALLOWED_EMAIL_DOMAINS` ile değişir).
- Şifre en az 10 karakter; scrypt özeti saklanır. Oturum anahtarı ve kodların da yalnızca özeti saklanır.
- Kod 6 haneli, 10 dakika geçerli, 5 deneme hakkı var, tek kullanımlık. Yeni kod için 60 saniye beklenir.
- Kullanıcı kaydı ancak kod doğrulanınca oluşur.
- E-posta başına 15 dakikada 5 giriş denemesi, saatte 5 kod e-postası.
- Oturum 7 gün; HttpOnly + SameSite=Strict çerez. Şifre sıfırlanınca bütün oturumlar kapanır.
- Bir e-postanın kayıtlı olup olmadığı yanıtlardan anlaşılmaz.
- Hesap silinince kullanıcı, oturum ve bekleyen kod kayıtları silinir.
- HTTPS ile yayınlanırsa backend'e `COOKIE_SECURE=true` verilmeli ve `ALLOWED_ORIGINS` güncellenmeli.

## n8n webhook anahtarı (herkes kendi bilgisayarında bir kez yapar)
n8n webhook'u `X-ClubCheck-Key` başlığı olmayan istekleri 403 ile reddeder. Anahtar repoda değildir:

1. Rastgele bir anahtar üretin ve `.env` içine yazın: `CLUBCHECK_WEBHOOK_KEY=...`
2. `n8n/clubcheck_workflow.json` dosyasını n8n'e yeniden aktarın, Gemini anahtarınızı seçin.
3. Webhook düğümü -> Authentication: **Header Auth** -> yeni credential. Name: `X-ClubCheck-Key`, Value: `.env` içindeki anahtar.
4. Akışı yayınlayın (Publish), eski kopyasını kapatın, `docker compose up -d backend` çalıştırın.

`eval/run_eval.mjs` anahtarı `.env` dosyasından kendisi okur.

## Testler
`docker compose exec backend pytest -q` (testler geçici veritabanı kullanır, gerçek hesaplara dokunmaz)
