# ClubCheck — AGÜ Öğrenci Kulüpleri Ön Kontrol Sistemi (n8n + Gemini + Web UI)

Bu proje, **SGN 210** dersi kapsamında Abdullah Gül Üniversitesi (AGÜ) **Öğrenci Kulüpleri Yönergesi**'ne göre sentetik etkinlik planlarını ön kontrolden geçiren **insan denetimli (HITL)** bir karar destek prototipidir.

## Klasör Yapısı

- `docker-compose.yml` — Lokal `n8n` (`:5678`) ve statik Web Frontend (`:8080`) servisleri
- `n8n/clubcheck_workflow.json` — n8n'e doğrudan içe aktarılabilir (Import) hibrit workflow:
  1. `Webhook (Frontend PDF)` (`POST /webhook/clubcheck`)
  2. `PDF Metnini Cikar` (Yüklenen PDF'ten metin okuma)
  3. `PII Guardrail + Deterministik Kontrol` (Kişisel veri yakalarsa durdurma + 14 gün tarih/imza kural hesabı)
  4. `AI Agent (AGU Yonerge Denetcisi)` + `Google Gemini Chat Model` (15 sayfalık resmi yönerge ile karşılaştırma, prompt-injection savunması)
  5. `Alinti Dogrulayici ve Birlestirici` (Gemini'nin yazdığı alıntının resmi yönergede birebir geçip geçmediğini doğrulama)
  6. `Respond to Webhook` (Frontend'e JSON + zorunlu *"onay değildir"* uyarısı)
- `frontend/index.html` — PDF sürükle-bırak yükleme, opsiyonel sabit şablon alanları, Kırmızı/Sarı bayrak kartları ve insan kararı (**Kabul Et / Reddet / Koordinatörlüğe Sor**) arayüzü
- `backend/` — FastAPI servisi (`:8000`). `POST /api/chat`: **Yönerge Asistanı** chatbot'u. Mesajda kişisel veri varsa Gemini'ye göndermeden durdurur, yönergenin tamamını bağlam olarak verir ve modelin yazdığı her alıntıyı yönergede birebir doğrular (n8n'deki PII ve alıntı doğrulayıcı ile aynı kurallar). `GET /api/health`: durum kontrolü.
- Giriş sistemi (kayıt, e-posta doğrulama, şifre sıfırlama, hesap silme): [docs/giris-sistemi.md](docs/giris-sistemi.md)
- `data/agu_yonerge_clean.txt` — Resmi AGÜ Öğrenci Kulüpleri Yönergesi'nden çıkarılmış temiz UTF-8 metin (`/home/node/.n8n-files:ro` olarak n8n'e bağlanır)
- `data/source_checklist.md` — Resmi kaynak doğrulama kaydı (URL, tarih, SHA-256)
- `data/sample_synthetic_plan.pdf` ve `data/scenarios/` — Sistemi hemen denemek için sentetik test etkinlik planı PDF'leri ve cevap anahtarı

---

## Hızlı Kurulum ve Çalıştırma (3 Adım)

### 1. Docker ile Başlat
```bash
docker compose up -d
```
- **n8n Arayüzü:** http://localhost:5678
- **ClubCheck Frontend:** http://localhost:8080 (ilk açılışta hesap oluşturun)
- **Yerel posta kutusu:** http://localhost:8025 (gerçek e-posta ayarlanmadıysa doğrulama kodları buraya düşer)

### 2. n8n'e Workflow'u Yükle ve Gemini API Key Ekle
1. http://localhost:5678 adresini açın (ilk girişte lokal n8n hesabı oluşturun).
2. Sağ üst menüden **Import from File** → `n8n/clubcheck_workflow.json` dosyasını seçin.
3. Workflow içindeki **Google Gemini Chat Model** node'una tıklayın → **Credential to connect with** → **Create New Credential** → Google AI Studio'dan aldığınız ücretsiz **Gemini API Key**'i girip kaydedin. *(API anahtarı yalnızca n8n Credentials içinde saklanır; asla kodlara veya GitHub'a yazılmaz.)*
4. **Webhook** düğümüne gizli anahtarı ekleyin: [docs/giris-sistemi.md](docs/giris-sistemi.md#n8n-webhook-anahtarı-herkes-kendi-bilgisayarında-bir-kez-yapar)
5. Sağ üstten workflow'u **Active** (Publish / Aktif) konumuna getirin.

### 3. Frontend'den Test Et
1. http://localhost:8080 adresini açın.
2. `data/sample_synthetic_plan.pdf` dosyasını sürükleyip bırakın.
3. **Ön Kontrol Başlat (n8n → Gemini)** butonuna basın.
4. Gelen Kırmızı/Sarı bayrakları ve alıntı doğrulama rozetlerini inceleyip insan kararını işaretleyin.

### 4. Yönerge Asistanı (Chatbot)
1. `.env.example` dosyasını `.env` adıyla kopyalayın ve `GEMINI_API_KEY=` satırına Gemini anahtarınızı yazın. *(`.env` git'e gönderilmez.)*
   > **Anahtar hakkında:** Anahtar https://aistudio.google.com/apikey adresinden ücretsiz alınır. Herkes kendi anahtarını kullanır, anahtar kimseyle paylaşılmaz; paylaşılırsa ücretsiz kota da ortak harcanır. Anahtar iki ayrı yere girilir: n8n arayüzüne (bölüm 2, PDF kontrolü için) ve `.env` dosyasına (chatbot için). İkisine de aynı anahtarı yazabilirsiniz.
2. Backend'i yeniden başlatın: `docker compose up -d --build backend`
3. http://localhost:8000/api/health adresinde `"gemini_key_configured": true` görünmeli.
4. Frontend'de sağ alttaki 💬 düğmesiyle asistanı açın. Ekranda bir kontrol raporu açıksa **"Açık raporu bağlama ekle"** seçeneğiyle o rapordaki bayraklar hakkında da soru sorabilirsiniz.

### 5. Testler
Testler backend container'ı içinde çalışır; bilgisayarda Python kurulu olması gerekmez.

```bash
# Mantık testleri (Gemini'ye gitmez, birkaç saniye sürer): kişisel veri, alıntı ve madde
# doğrulama, Gemini yoğun/takılı/RECITATION durumlarında tekrar deneme ve yedek modele geçiş
docker compose exec backend pytest -q

# Gerçek Gemini ile ~50 senaryo (yönerge soruları, konu dışı, prompt injection, onay talebi,
# kişisel veri, rapor bağlamı, geçersiz girdi). Gemini kotası harcar, 2-3 dakika sürer.
docker compose exec backend python tests/live_eval.py --verbose
```

> Not: Servisler yalnızca bu bilgisayardan (`127.0.0.1`) erişilebilir; aynı ağdaki başka cihazlar erişemez.

Kişisel veri ve alıntı doğrulama kuralları backend'de `/api/check-pii` ve `/api/verify-citations` uç noktalarıyla da sunulur. n8n'in bunları kullanması için: [docs/n8n-backend-entegrasyonu.md](docs/n8n-backend-entegrasyonu.md)

---

## Güvenlik ve Ders Kuralları
- **Yalnızca Sentetik Veri:** Gerçek kulüp, kişi, imza, bütçe, TC Kimlik, telefon veya kişisel e-posta içeren dosyalar yüklemeyin.
- **Otomatik Pause/Stop:** Kişisel veri tespit edilirse n8n akışı Gemini'ye hiç istek atmadan durdurulur.
- **Onay Yetkisi Yoktur:** ClubCheck yalnızca ön kontrol metni üretir; resmi başvuru ve onay tamamen insanlardadır.
