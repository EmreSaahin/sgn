# ClubCheck — n8n PII Guardrail & Gemini Hata Dalı Kanıt Raporu

**Hazırlayan:** Emre Şahin (`pii-guardrail` dalı)  
**Tarih:** 2026-12-20  
**Kapsam:** `n8n/clubcheck_workflow.json` içindeki geliştirilmiş PII filtresi (TC 10–11. hane checksum, aralıklı/tireli TC, ISO 7064 Mod-97 TR IBAN) ve Gemini API hata dalı (`onError: continueErrorOutput`) için canlı doğrulama kanıtları.

---

## 1. Sentetik PII Test PDF'i ve Canlı Durdurma Kanıtı

- **Test Dosyası:** `data/scenarios/senaryo_9_pii_tc_ve_iban_durdurma.pdf`
- **Veri Güvenliği:** Belgedeki tüm veriler %100 sentetiktir. `100 000 001 46` resmi TC checksum algoritması için standart yapay test vektörüdür; `TR33 0006 1005 1978 6457 8413 26` ise ISO-13616 uluslararası kamusal örnek IBAN'dır. Hiçbir gerçek kişiye veya banka hesabına ait değildir.
- **Test Komutu:** `POST http://localhost:5678/webhook/clubcheck` (`file=@data/scenarios/senaryo_9_pii_tc_ve_iban_durdurma.pdf`)

### Canlı Arayüz Kanıt Ekran Görüntüsü (`eval/screenshots/s9_pii_tc_iban_blocked.png`)

![S9 PII TC ve IBAN Durdurma](screenshots/s9_pii_tc_iban_blocked.png)

*Yukarıdaki ekran görüntüsünde `senaryo_9_pii_tc_ve_iban_durdurma.pdf` yüklendiğinde sistemin 1. adımda (`Kişisel veri taraması — Durduruldu`) durduğu, `tc_kimlik_no, iban` tespiti yaptığı ve Kural Motoru / Gemini / Alıntı Doğrulama adımlarının hiç çalıştırılmadığı görülmektedir.*

### Canlı n8n Yanıtı (Gemini Çağrılmadan Durduruldu)
```json
{
  "status": "blocked",
  "reason": "pii_detected",
  "pii_types": ["tc_kimlik_no", "iban"],
  "file_name": "senaryo_9_pii_tc_ve_iban_durdurma.pdf",
  "checked_at": "2026-12-20T13:58:16.628Z",
  "message": "DURDURULDU (Pause/Stop): Yüklenen belgede kişisel veri tespit edildi (tc_kimlik_no, iban). Güvenlik ve KVKK/ders kuralları gereği belge yapay zekaya gönderilmedi. Yalnızca sentetik veri yükleyin.",
  "flags": [],
  "pause_stop_recommended": true,
  "disclaimer": "UYARI: Güvenlik kontrolü nedeniyle işlem durduruldu ve veri harici yapay zekaya gönderilmedi."
}
```

### PII Guardrail Doğrulama Özeti (19/19 Birim Testi + 3 Canlı Webhook Testi)

| Kategori | Test Örneği (Sentetik) | Beklenen | Sonuç |
| :--- | :--- | :--- | :--- |
| Bitişik geçerli TC | `10000000146` | Engelle (`tc_kimlik_no`) | PASS |
| Boşluklu / tireli geçerli TC | `100 000 001 46`, `100-000-001-46` | Engelle (`tc_kimlik_no`) | PASS |
| Negatif-mod geçerli TC | `19191919190`, `191 919 191 90` | Engelle (`tc_kimlik_no`) | PASS |
| Geçersiz 11 haneli fatura/sipariş no | `12345678901`, `123 456 789 01` | İzin ver (yanlış alarm yok) | PASS |
| 12 haneli barkod / 0 ile başlayan 11 hane | `100000001469`, `01234567890` | İzin ver (yanlış alarm yok) | PASS |
| Geçerli TR IBAN (bitişik/boşluklu/tireli/küçük harf) | `TR33 0006 1005 1978 6457 8413 26` | Engelle (`iban`) | PASS |
| Geçersiz yer tutucu TR IBAN (Mod-97 başarısız) | `TR00 0000 0000 0000 0000 0000 00` | İzin ver (yanlış alarm yok) | PASS |
| Birleşik TC + IBAN PDF (`senaryo_9`) | `100 000 001 46` + `TR33 ... 26` | Engelle (`tc_kimlik_no`, `iban`) | PASS (Canlı) |
| Cep telefonu ve kişisel e-posta | `0532 123 45 67`, `ali.veli@gmail.com` | Engelle (`telefon_numarasi`, `kisisel_eposta`) | PASS |
| İzinli kurumsal e-posta | `kulup@agu.edu.tr` | İzin ver | PASS |

---

## 2. Gemini API Hata Dalı (`onError: continueErrorOutput`) ve Canlı Kanıt

- **Mimari Değişiklik (`n8n/clubcheck_workflow.json`):**
  - `AI Agent (AGU Yonerge Denetcisi)` düğümünde `retryOnFail: true` (`maxTries: 3`, `waitBetweenTries: 3000`) ve `onError: "continueErrorOutput"` etkinleştirildi.
  - Başarılı çıkış (`index 0`) → `Alinti Dogrulayici ve Birlestirici` → `Respond to Webhook (Basarili)` (HTTP 200).
  - Hata çıkışı (`index 1`) → `Gemini Hata Mesaji Hazirla` → `Respond to Webhook (AI Hatasi)` (HTTP 503 + anlaşılır Türkçe JSON + zorunlu uyarı).
- **Desteklenen Hata Sınıfları (6/6 Birim Testi Geçti):** `service_unavailable` (503), `rate_limit` (429), `auth_error` (401/403), `model_unavailable` (404), `timeout` ve `ai_service_error` (genel).

### Canlı Arayüz Kanıt Ekran Görüntüsü (`eval/screenshots/gemini_503_error_ui.png`)

![Gemini HTTP 503 Hata Ekranı](screenshots/gemini_503_error_ui.png)

*Yukarıdaki ekran görüntüsünde Gemini hata dalı tetiklendiğinde arayüzün ham JSON yerine temiz **"Yapay Zekâ Servis Hatası (HTTP 503)"** mesajını, 4 adımlı akış zaman çizelgesini (`Kişisel veri taraması: Tamamlandı`, `Kural motoru: Tamamlandı`, `Yönerge karşılaştırması: Durduruldu`, `Alıntı doğrulama: Çalıştırılmadı`) ve zorunlu onay değildir uyarısını gösterdiği görülmektedir.*

### Canlı Hata Dalı Yanıtı (Geçici Geçersiz Model ile Tetiklenen Canlı Test)
- **HTTP Durum Kodu:** `HTTP/1.1 503 Service Unavailable` (`Access-Control-Allow-Origin: *`)
- **Dönen JSON:**
```json
{
  "status": "error",
  "reason": "gemini_error",
  "error_type": "ai_service_error",
  "file_name": "senaryo_3_tamamen_temiz_plan.pdf",
  "checked_at": "2026-12-20T13:58:51.555Z",
  "message": "Yapay zekâ analizi (Gemini) beklenmeyen bir hata nedeniyle tamamlanamadı. Güvenlik gereği işlem durduruldu; lütfen tekrar deneyin veya resmi yönergeden manuel kontrol yapın.",
  "flags": [],
  "pause_stop_recommended": true,
  "disclaimer": "UYARI: Yapay zekâ servisi yanıt veremediği için ön kontrol tamamlanamadı. Bu sonuç kesinlikle etkinlik onayı anlamına gelmez; manuel yönerge kontrolü gereklidir."
}
```
- Hata dalı canlı doğrulandıktan sonra üretim modeli (`models/gemini-3.5-flash-lite`, `maxTries: 3`) geri yüklendi ve temiz plan (`senaryo_3_tamamen_temiz_plan.pdf`) ile normal akışın `status: "checked"` döndüğü doğrulandı.

---

## 3. Two-Page Brief Summary (English — Ready for Brief Merge)

> **n8n PII Guardrail & Error-Handling Hardening (Emre Şahin):** To enforce our Pause/Stop privacy boundary before any external LLM call, the n8n `PII Guardrail` Code node was upgraded with official Turkish TC Kimlik No checksum validation (eliminating false alarms on 11-digit invoice/order numbers), spaced/hyphenated TC detection, and ISO 7064 Mod-97 Turkish IBAN blocking. Validation passed 19/19 unit tests and live webhook testing with a 100% synthetic PII test PDF (`data/scenarios/senaryo_9_pii_tc_ve_iban_durdurma.pdf`), returning `status: "blocked"` (`pii_types: ["tc_kimlik_no", "iban"]`) with zero Gemini API calls. In addition, an explicit `continueErrorOutput` error branch (`Gemini Hata Mesaji Hazirla` → `Respond to Webhook (AI Hatasi)`) was added to the `AI Agent` node after 3 automatic retries, returning HTTP 503 with a clear Turkish recovery message and non-approval disclaimer so upstream AI outages never fail silently or display a misleading "no violations found" state.
