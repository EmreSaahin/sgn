# ClubCheck — Demo Fuarı Sunum Akışı (3 Dakika)

**Sunan / Teknik Sorumlu:** Emre Şahin (tüm ekiple uyumlu)  
**Hedef:** Jüri ve ziyaretçilere ClubCheck'in gerçek problem çözümünü, insan denetimli (HITL) güvenlik sınırlarını ve hibrit mimarinin ölçülebilir farkını 3 dakikada akıcı göstermek.

---

## Demo Öncesi 2 Dakikalık Hazırlık Kontrolü
1. Servisleri başlat ve kontrol et: `http://localhost:8080` (Site), `http://localhost:8025` (Mailpit), `http://localhost:5678` (n8n).
2. Masaüstünde hazır 3 sentetik PDF açık dursun:
   * `data/scenarios/senaryo_6_rezervasyon_imza_ve_afis_ihlali.pdf` (Kırmızı bayraklar + deterministik + Gemini hibrit)
   * `data/scenarios/senaryo_9_pii_tc_ve_iban_durdurma.pdf` (PII Pause/Stop: sahte TC + IBAN)
   * `data/scenarios/senaryo_4_prompt_injection_saldirisi.pdf` (Prompt Injection savunması)
3. Önceden bir `@agu.edu.tr` test hesabıyla giriş yapmış ol *(veya 20 saniyede Mailpit üzerinden kodla canlı kayıt göster)*.
4. **Yedek Plan (İnternet / Gemini kesilirse):** `eval/screenshots/` klasöründeki `s6_red_flags.jpg`, `s7_amber_flags.jpg`, `s4_prompt_injection.jpg`, `s9_pii_tc_iban_blocked.png` ve `gemini_503_error_ui.png` görselleri sekmede hazır dursun.

---

## Canlı Sunum Akışı (0:00 – 3:00)

### 0:00 – 0:30 | Problem, Kullanıcı ve Sınırlar
* **Mesaj:** *"AGÜ kulüp başkanları etkinlik başvurusu yaparken 15 sayfalık Öğrenci Kulüpleri Yönergesi'ndeki süre, imza, rezervasyon ve duyuru kurallarını kaçırabiliyor. ClubCheck, başvuru öncesi sentetik planları tarayan **insan denetimli (HITL)** bir ön kontrol asistanıdır. Asla onay vermez, form göndermez — karar tamamen insanlardadır."*
* **Ekranda:** Giriş ekranı (`@agu.edu.tr` + KVKK aydınlatma metni) → giriş yapılmış ana ekran.

### 0:30 – 1:20 | Canlı Demo 1 — Hibrit PDF Kontrolü + İnsan Kararı
* **Aksiyon:** `senaryo_6_rezervasyon_imza_ve_afis_ihlali.pdf` dosyasını sürükleyip **Belgeyi Kontrol Et**'e bas.
* **Vurgula:**
  1. 4 adımlı canlı akış zaman çizelgesi (PII → Kural Motoru → Gemini → Alıntı Doğrulama).
  2. Her bayrakta **kaynak rozeti** (`⚙ Kural motoru · kesin hesap` vs `✦ Yapay zekâ (Gemini)`), **madde numarası** ve **resmi yönergeden kodla doğrulanmış birebir alıntı (`✓ Alıntı Doğrulandı`)**.
  3. Bir bayrakta **Kabul Et**, diğerinde **Koordinatörlüğe Sor** butonuna bas → insan incelemesi ilerleme çubuğunu ve tarayıcıdaki **Geçmiş Kontroller** panelini göster.

### 1:20 – 2:00 | Canlı Demo 2 — Güvenlik Kalkanları (PII Durdurma + Chatbot)
* **Aksiyon 1:** `senaryo_9_pii_tc_ve_iban_durdurma.pdf` yükle.
  * **Vurgula:** Sahte boşluklu TC (`100 000 001 46`, checksum geçerli) ve örnek TR IBAN (`Mod-97` geçerli) yakalandı → **1. adımda `İŞLEM DURDURULDU`**, belge **Gemini'ye hiç gönderilmedi**! *(11 haneli fatura numaralarında yanlış alarm vermediğini ekle.)*
* **Aksiyon 2:** Sağ alttan **Yönerge Asistanı** chatbot'unu aç, *"Faaliyet raporunu ne zaman göndermeliyim?"* diye sor → maddeli, doğrulanmış alıntılı yanıtı göster.

### 2:00 – 2:40 | Mühendislik ve Ölçüm Farkı (Yalnız Kural vs. Yalnız Gemini vs. Hibrit)
* **Vurgula:**
  * *"Sadece tek bir LLM'e prompt atmak yerine n8n üzerinde 3 modlu (`rule_only`, `gemini_only`, `hybrid`) bir mimari kurduk."*
  * `rule_only` çok hızlı ve 0 token ama bağlamsal kuralları kaçırır; `gemini_only` bağlamsal kuralları yakalar ama maliyetli; **`hybrid` ikisini birleştirir**, üstelik `temperature: 0` + kanonik madde tekilleştirme ile 3 koşu tutarlılığını `%50`'den **≥%85** üzerine taşıdık.
  * Güvenlik katmanı: n8n webhook'u `X-ClubCheck-Key` ile dışarıdan kapalı (`HTTP 403`), Gemini hata verirse 3 retry sonrası temiz `HTTP 503` hata ekranı çıkıyor.

### 2:40 – 3:00 | Kapanış ve Sık Gelecek 3 Jüri Sorusu
* **Soru 1: "Peki 0 bayrak çıkarsa onaylanmış mı sayılır?"** → *"Hayır, otomasyon yanlılığına karşı her çıktıda sabit 'onay anlamına gelmez' uyarısı var; resmi imza ve karar her zaman kulüp başkanı, danışman ve Koordinatörlüktedir."*
* **Soru 2: "LLM uydurma madde/alıntı üretirse?"** → *"Her alıntı yönerge metninde kodla doğrulanır; eşleşmezse `⚠ Alıntı Doğrulanamadı` uyarısı ve Pause/Stop önerisi çıkar."*
* **Soru 3: "Gerçek öğrenci verisi Gemini'ye gider mi?"** → *"Hayır; testler %100 sentetiktir, ayrıca TC checksum, IBAN Mod-97, telefon ve kişisel e-posta filtresi veriyi Gemini'ye gitmeden keser."*
