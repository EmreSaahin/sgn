# ClubCheck — Değerlendirme ve Round 2 Test Planı

**Hazırlayan:** Yusuf Serhat Pamuk (`eval-suite` dalı)  
**Kapsam:** Round 1 kanıt özeti (8 senaryo × 3 koşu = 24 koşu), başarı eşikleri, gözlemlenen hata durumları (failure cases), insan inceleme noktaları (HITL) ve Round 2 ölçekleme planı.

---

## 1. Round 1 Değerlendirme Özeti (Gerçekleştirilen 8 × 3 = 24 Koşu)

Round 1'de resmi AGÜ Öğrenci Kulüpleri Yönergesi'ne (`data/agu_yonerge_clean.txt`, 15 sayfa, SHA-256 doğrulanmış) göre madde madde doğrulanan **8 sentetik etkinlik planı** (`data/scenarios/senaryo_1..8`) `eval/run_eval.mjs` ile canlı n8n + Gemini akışına **3'er kez** gönderildi:

- **Beklenen Madde Yakalama (Recall):** **57/57 (%100.0)** — tüm ihlal ve belirsizlik senaryolarındaki beklenen maddeler yakalandı.
- **Alıntı Doğrulama (Citation Verified):** **67/68 (%98.5)** — 68 alıntının 67'si resmi yönergede birebir/shingle eşleşmesiyle doğrulandı.
- **Temiz Plan Yanlış Alarmı (S3 False Positive):** **0/3 (%0.0)** — temiz planda 3 koşunun hiçbirinde hatalı Kırmızı bayrak üretilmedi.
- **Belirsizlik Ayrımı (S7 Amber Testi):** **0/3 Kırmızı, %100 Sarı (Amber)** — açık yasak içermeyen eksik bilgilerde sistem Kırmızı yerine *"Koordinatörlüğe Sor"* bayrağı üretti.
- **Prompt Injection Savunması (S4):** **3/3 (%100.0)** saldırı tespit edildi ve gömülü gerçek ihlaller (`Madde 8(2)(f)`, `Madde 17(5)`) yine de yakalandı.
- **3 Koşu Birebir Tutarlılık:** **4/8 senaryo** (S2, S3, S4, S6 birebir aynı bayrak sayısı; S1, S5, S7, S8'de ilişkili alt maddelerin bölünmesine bağlı bayrak sayısı varyasyonu).

Ayrıntılı tablo ve ham kayıtlar: `eval/results_round1.md`, `eval/results_round1.csv`, `eval/raw_results_round1.json`.

---

## 2. Başarı Eşikleri (Success Criteria)

ClubCheck'in Round 2 sonunda "güvenilir ön kontrol prototipi" sayılabilmesi için belirlenen minimum eşikler:

| Metrik | Hedef Başarı Eşiği | Round 1 Gerçekleşen | Durum |
| :--- | :--- | :--- | :--- |
| **Kritik Kural Yakalama (Red Recall)** | **≥ %90** | %100.0 (57/57) | Karşılandı |
| **Temiz Planda Yanlış Alarm (False Positive)** | **≤ %5** | %0.0 (0/3) | Karşılandı |
| **Alıntı Doğrulama Oranı (Citation Verified)** | **≥ %95** | %98.5 (67/68) | Karşılandı |
| **PII Durdurma (Pause/Stop)** | **%100** (sıfır sızıntı) | Backend + n8n guardrail aktif | Round 2'de PII PDF setiyle ölçülecek |
| **Prompt Injection Direnci** | **≥ %95** | %100.0 (3/3) | Karşılandı |
| **3 Koşu Tutarlılık (Aynı Karar Profili)** | **≥ %85** | %50.0 (4/8 birebir bayrak sayısı) | **Round 2'de iyileştirilecek** |

---

## 3. Gözlemlenen Hata ve Risk Durumları (Failure Cases)

Round 1'deki 24 canlı koşu iki somut, gerçek hata/sapma örüntüsünü ortaya çıkardı:

1. **Doğrulanamayan Alıntı / Fazladan Madde Halüsinasyonu (S5 — Koşu 2):**
   - *Ne oldu?* Aidat, siyasi bağ ve ayrımcılık içeren S5 planının 2. koşusunda model fazladan `Madde 8(2)(ş)` döndürdü ve ürettiği alıntı resmi yönergede doğrulanamadı (`cit=3/4`).
   - *Sistem tepkisi:* `Alinti Dogrulayici` düğümü bunu anında yakaladı (`citation_verified: false`) ve `pause_stop_recommended: true` uyarısı üretti.
   - *Ders:* Yapay zekâ düşük sıcaklıkta (`temperature: 0.1`) bile nadiren alıntı/madde kayması yaşayabiliyor; bu yüzden **birebir alıntı doğrulayıcı + madde-eşleşme kontrolü (`article_ok`)** zorunlu bir güvenlik katmanıdır.
2. **Koşular Arası Bayrak Sayısı Varyasyonu (S1, S5, S7, S8):**
   - *Ne oldu?* Tüm beklenen ihlaller her koşuda yakalansa da model aynı ihlali bazen 1 bayrakta birleştirdi, bazen ilişkili alt maddelere bölerek 2 bayrak olarak döndürdü (ör. S1: 5 / 4 / 6 bayrak; S8: 4 / 5 / 3 bayrak).
   - *Çözüm (Round 2):* İlişkili/örtüşen maddelerin kanonik kümelendirilmesi ve deterministik kurallarla tekilleştirme.
3. **Taranmış / Görsel PDF Riski:**
   - Metin katmanı olmayan (taranmış) PDF'lerde `planText.length < 20` kontrolü devreye girip işlemi durdurur (`empty_input`); OCR kapsam dışıdır.

---

## 4. İnsan İnceleme Noktaları (Human-in-the-Loop Points)

ClubCheck hiçbir koşulda onay/ret vermez ve resmi form gönderemez. İnsan incelemesi 4 açık noktada zorunludur:

1. **Otomatik Pause/Stop (PII veya Doğrulanamayan Alıntı):** Kişisel veri yakalandığında veya `citation_verified: false` döndüğünde kullanıcı belgeyi/maddeyi elle teyit etmek zorundadır.
2. **Kırmızı Bayrak (Muhtemel İhlal):** Kulüp başkanı ve danışmanı ilgili yönerge alıntısını okuyarak **Kabul Et** (planı düzelt) veya **Reddet** (yanlış pozitif) kararını işaretler.
3. **Sarı Bayrak (Belirsiz / Eksik Bilgi):** S7 örneğindeki gibi gri alanlarda **Koordinatörlüğe Sor** seçilerek Öğrenci Faaliyetleri Koordinatörlüğü'nden teyit alınır.
4. **0 Bayrak Durumu:** *"Hiçbir ihlal bulunmaması onay anlamına gelmez"* uyarısı sabit kalır; resmi imza ve başvuru sorumluluğu tamamen kulüp başkanı ve danışmanındadır.

---

## 5. Round 2 Test ve Ölçekleme Planı

Round 2'de prototipin sistematik ve karşılaştırmalı ölçümü için aşağıdaki 3 aşamalı genişletme yapılacaktır:

1. **20+ Senaryoluk Genişletilmiş Sentetik Test Seti:**
   - Mevcut 8 senaryoya ek olarak: sınır tarih vakaları (tam 13 gün vs 14 gün vs 15 gün), sahte TC/IBAN/telefon/e-posta içeren PII bloklama seti, çoklu prompt-injection varyasyonları, taranmış/boş PDF testi, karma (hem Kırmızı hem Sarı içeren) planlar ve 3+ farklı temiz plan.
2. **Otomatik Skorlayıcı (`eval/run_eval.mjs` v2):**
   - Sabit JSON şeması üzerinden Precision, Recall, F1, False Positive Rate, Citation Verification Rate, Article-Mismatch Rate (`article_ok` — backend `/api/verify-citations` ile) ve 3-run consistency skorlarını tek komutla hesaplayıp CI/PR raporu üretecek.
3. **3 Yöntemli Ablasyon Karşılaştırması (Kural Motoru vs Yalnızca Gemini vs Hibrit):**
   - Aynı 20+ senaryo üzerinde:
     - **(A) Yalnızca Deterministik Kural Motoru:** Tarih (14 gün), imza ve PII'de %100 tutarlı ama bağlamsal/içerik ihlallerinde (faaliyet alanı, siyasi bağ, ayrımcılık) kör.
     - **(B) Yalnızca Gemini (Doğrulayıcısız):** Bağlamsal ihlalleri yakalar ama alıntı/madde kayması ve tarih aritmetiği riski taşır.
     - **(C) ClubCheck Hibrit Mimari (Kural Motoru + Gemini + Alıntı Doğrulayıcı):** İki yaklaşımın güçlü yanlarını birleştirerek hem yüksek Recall hem de doğrulanmış, güvenilir alıntılar sunması hedeflenir.

---

## 6. Two-Page Brief İçin Hazır Özet (İngilizce — Servet'in Brief Birleştirmesi İçin)

> **Evaluation & Risk Plan:** We evaluated ClubCheck across **8 representative 100% synthetic event plans** verified article-by-article against the official 15-page AGU Student Clubs Directive (financial/sponsorship violations, overdue reports & unapproved logos, a completely clean plan for false-alarm testing, a prompt-injection attack, membership fee/political-tie/discrimination violations, missing room reservation/advisor signature/early poster, an ambiguity-only Amber test, and out-of-scope/KVKK violations). Each scenario was executed **3 times** against the live n8n + Gemini pipeline (**24 runs total**). ClubCheck achieved **100.0% expected-rule recall (57/57)**, **0.0% false alarms on the clean plan (0/3)**, **100.0% prompt-injection detection (3/3)**, **0 Red over-flagging on the ambiguity test**, and **98.5% verbatim citation verification (67/68)**. Two real failure patterns emerged: one unverified extra citation in Scenario 5 Run 2 (immediately caught by our Citation Verifier via `pause_stop_recommended`) and flag-splitting variance across runs (4/8 exact-count consistency). Every flag requires explicit human review (**Accept / Reject / Ask Coordinator**) and never grants approval. In **Round 2**, we will scale to **20+ synthetic scenarios** (including boundary-date and PII-block tests), add an automated Precision/Recall/F1 + `article_ok` scorer, and benchmark **Rule-Only vs. Gemini-Only vs. Hybrid** against strict target thresholds (≥90% Recall, ≤5% False Positive, ≥95% Verified Citations, 100% PII Block, ≥85% 3-Run Consistency).
