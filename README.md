# ClubCheck — AGÜ Öğrenci Kulüpleri Ön Kontrol Sistemi

Bu proje, **SGN 210** dersi kapsamında Abdullah Gül Üniversitesi (AGÜ) **Öğrenci Kulüpleri Yönergesi**'ne (15 sayfa) göre sentetik etkinlik planlarını ön kontrolden geçiren **insan denetimli (HITL)** bir karar destek sistemidir.

## Mimari ve Klasör Yapısı

```
Tarayıcı (:8080) -> nginx -> /api/... -> FastAPI Backend (oturum kontrolü) -> n8n (:5678, X-ClubCheck-Key) veya Gemini
```

- `docker-compose.yml` — Lokal `n8n` (`:5678`), `frontend` + `nginx` (`:8080`), FastAPI `backend` (`:8000`) ve geliştirme posta kutusu `mailpit` (`:8025`) servisleri *(tüm portlar `127.0.0.1` ile yalnızca bu bilgisayara bağlıdır)*
- `n8n/clubcheck_workflow.json` — n8n'e içe aktarılabilir 16 düğümlü hibrit akış:
  1. `Webhook (Frontend PDF)` (`POST /webhook/clubcheck`, `X-ClubCheck-Key` Header Auth zorunlu)
  2. `PDF Metnini Cikar` & `Resmi AGU Yonergesini Oku` (`/home/node/.n8n-files/agu_yonerge_clean.txt`)
  3. `PII Guardrail + Deterministik Kontrol` (TC 10–11. hane checksum + aralıklı TC + ISO 7064 Mod-97 TR IBAN + telefon + kişisel e-posta engellemesi; PDF ve form alanlarından deterministik kural hesabı)
  4. `Sadece Kural Modu mu?` (`check_mode`: `hybrid` varsayılan | `rule_only` | `gemini_only`)
  5. `AI Agent (AGU Yonerge Denetcisi)` + `Google Gemini Chat Model` (`gemini-3.5-flash-lite`, `temperature: 0`, kanonik madde kuralları, 3 retry + `onError: continueErrorOutput` HTTP 503 hata dalı)
  6. `Alinti Dogrulayici ve Birlestirici` (birebir/shingle alıntı doğrulama, örtüşen madde ailesi tekilleştirme, verisiz `audit_log` ve `elapsed_ms`)
- `frontend/` — Giriş/kayıt ekranları (`giris.html`, `aydinlatma.html`), PDF yükleme, canlı 4 adımlı zaman çizelgesi, Kırmızı/Sarı bayrak kartları, insan kararı (**Kabul Et / Reddet / Koordinatörlüğe Sor**), tarayıcı geçmiş paneli ve **Yönerge Asistanı** sohbet arayüzü
- `backend/` — FastAPI servisi (`:8000`): `@agu.edu.tr` kimlik doğrulama (`auth.py`), oturum kontrollü n8n proxy (`plan_check.py`), **Yönerge Asistanı** chatbot (`POST /api/chat`), sağlık kontrolü (`GET /api/health`) ve `pytest` testleri
- `data/` — Resmi AGÜ yönergesi temiz metni (`agu_yonerge_clean.txt`), SHA-256 kaynak kaydı (`source_checklist.md`) ve sentetik test PDF'leri (`scenarios/`, `cevap_anahtari.md`)
- `docs/` — [giris-sistemi.md](docs/giris-sistemi.md), [SECURITY_AND_RECOVERY.md](docs/SECURITY_AND_RECOVERY.md), [DEMO_FAIR_SCRIPT.md](docs/DEMO_FAIR_SCRIPT.md), [TEAM_LOG.md](docs/TEAM_LOG.md)

---

## Sıfırdan Kurulum Rehberi (Temiz Bilgisayar — 5 Dakika)

**Gereksinimler:** Docker Desktop (çalışır durumda) ve ücretsiz bir Google AI Studio Gemini API anahtarı (https://aistudio.google.com/apikey).

### 1. Repoyu İndir ve `.env` Dosyasını Hazırla
```bash
git clone https://github.com/EmreSaahin/sgn.git
cd sgn
cp .env.example .env
```
`.env` dosyasını açıp iki alanı doldurun *(`.env` `.gitignore` ile engellidir, asla GitHub'a gitmez)*:
- `GEMINI_API_KEY=` → Kendi ücretsiz Gemini API anahtarınız
- `CLUBCHECK_WEBHOOK_KEY=` → Kendinizin ürettiği uzun, rastgele gizli metin *(ör. `openssl rand -hex 32`)*

### 2. Tüm Servisleri Docker ile Başlat
```bash
docker compose up -d --build
```
Açılan yerel adresler:
- **ClubCheck Arayüzü:** http://localhost:8080
- **Mailpit (Yerel Doğrulama Kodları):** http://localhost:8025
- **n8n Editörü:** http://localhost:5678
- **Backend Sağlık Kontrolü:** http://localhost:8000/api/health *(`"gemini_key_configured": true` görünmeli)*

### 3. n8n Akışını Yükle ve İki Credential'ı Bağla
1. http://localhost:5678 adresini açın (ilk kez açıyorsanız lokal n8n hesabı oluşturun).
2. Sağ üst menüden **Import from File** → `n8n/clubcheck_workflow.json` dosyasını seçin.
3. **`Google Gemini Chat Model`** düğümüne tıklayın → **Create New Credential** → Gemini API anahtarınızı kaydedin.
4. **`Webhook (Frontend PDF)`** düğümüne tıklayın → Authentication: **Header Auth** → **Create New Credential**:
   - **Name:** `X-ClubCheck-Key`
   - **Value:** 1. adımda `.env` içine yazdığınız `CLUBCHECK_WEBHOOK_KEY` değeri
5. Sağ üstten workflow'u **Publish / Active** konumuna getirin.

### 4. Kayıt Ol ve İlk Testi Çalıştır
1. http://localhost:8080 adresinde herhangi bir `@agu.edu.tr` adresiyle kayıt olun.
2. http://localhost:8025 (Mailpit) ekranından gelen 6 haneli kodu girip oturum açın.
3. `data/scenarios/senaryo_6_rezervasyon_imza_ve_afis_ihlali.pdf` dosyasını sürükleyip **Belgeyi Kontrol Et**'e basın.
4. PII durdurma testi için `data/scenarios/senaryo_9_pii_tc_ve_iban_durdurma.pdf` dosyasını yükleyip 1. adımda durduğunu doğrulayın.

---

## Değerlendirme Modları (`check_mode`: Kural / Gemini / Hibrit)

n8n webhook'u (`POST http://localhost:5678/webhook/clubcheck`, başlık: `X-ClubCheck-Key`) isteğe bağlı **`check_mode`** parametresini (form alanı veya `?check_mode=` query parametresi) destekler:

| `check_mode` | Çalışan Adımlar | Kullanım Amacı |
| :--- | :--- | :--- |
| **`hybrid`** *(varsayılan)* | PII Guardrail → Kural Motoru + Gemini (`temp: 0`) → Kanonik Birleştirme + Alıntı Doğrulama | Üretim ve ana değerlendirme modu |
| **`rule_only`** | PII Guardrail → Yalnızca Deterministik Kural Motoru *(Gemini hiç çağrılmaz, `ai_called: false`)* | Hız, 0 maliyet ve yalnız kural kıyaslaması |
| **`gemini_only`** | PII Guardrail → Kural Motoru atlanır → Yalnızca Gemini + Alıntı Doğrulama | LLM tek başına performans kıyaslaması |

Örnek komutlar:
```bash
# Yalnız kural modu (Gemini çağrılmaz, 0 token)
curl -X POST "http://localhost:5678/webhook/clubcheck?check_mode=rule_only" \
  -H "X-ClubCheck-Key: $CLUBCHECK_WEBHOOK_KEY" \
  -F "file=@data/scenarios/senaryo_1_sponsorluk_ve_gelir_ihlali.pdf"

# Yalnız Gemini modu
curl -X POST "http://localhost:5678/webhook/clubcheck?check_mode=gemini_only" \
  -H "X-ClubCheck-Key: $CLUBCHECK_WEBHOOK_KEY" \
  -F "file=@data/scenarios/senaryo_1_sponsorluk_ve_gelir_ihlali.pdf"
```
Her yanıt, süre/maliyet analizi ve izlenebilirlik için `check_mode`, `ai_called`, `elapsed_ms` ve kişisel verisiz `audit_log` alanlarını içerir.

---

## Otomatik Testler
```bash
# Backend mantık + kimlik doğrulama testleri (Gemini'ye gitmez, ~10 sn)
docker compose exec backend pytest -q

# Yönerge Asistanı canlı Gemini senaryoları (~51 senaryo, 2-3 dk)
docker compose exec backend python tests/live_eval.py --verbose

# Plan kontrolü 8 senaryo x 3 koşu değerlendirmesi (Node.js 18+)
node eval/run_eval.mjs --runs 3
```

## Sorun Giderme (Sık Karşılaşılan Durumlar)
| Sorun | Sebep ve Çözüm |
| :--- | :--- |
| `HTTP 403` veya *"n8n isteği reddetti"* | `.env` içindeki `CLUBCHECK_WEBHOOK_KEY` ile n8n Webhook `Header Auth` (`X-ClubCheck-Key`) değeri uyuşmuyor; ikisini eşitleyip `docker compose up -d --force-recreate backend` çalıştırın. |
| `Yapay Zekâ Servis Hatası (HTTP 503)` | Gemini API geçici olarak yoğun veya kota dolu. 3 otomatik deneme başarısız olunca sistem güvenli durdurur; 1–2 dk sonra tekrar deneyin. |
| Doğrulama kodu e-postaya gelmiyor | `.env`'de `SMTP_USER` boşsa kodlar gerçek e-postaya gitmez, yerel http://localhost:8025 (Mailpit) kutusuna düşer. |
| `Yüklenen PDF içeriği boş ya da okunamadı` | PDF taranmış/görsel olabilir; metin katmanı olan sentetik bir PDF yükleyin. |

---

## Güvenlik, Kurtarma ve Ders Kuralları
- Ayrıntılı tehdit/hata analizi, verisiz işlem kayıtları (audit log), durdurma (Pause/Stop) ve kurtarma adımları: [docs/SECURITY_AND_RECOVERY.md](docs/SECURITY_AND_RECOVERY.md)
- Giriş sistemi ve KVKK detayları: [docs/giris-sistemi.md](docs/giris-sistemi.md)
- Demo fuarı sunum rehberi: [docs/DEMO_FAIR_SCRIPT.md](docs/DEMO_FAIR_SCRIPT.md)
- **Onay Yetkisi Yoktur:** ClubCheck yalnızca ön kontrol metni üretir; resmi başvuru ve karar yetkisi tamamen insanlardadır.
