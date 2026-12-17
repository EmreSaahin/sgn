# n8n → Backend kural uç noktaları (entegrasyon notu)

**Kime:** n8n workflow'unu düzenleyen ekip arkadaşı.
**Amaç:** Kişisel veri (PII) ve alıntı doğrulama kuralları şu an iki yerde yazılı: n8n'deki Code düğümlerinde (JavaScript) ve backend'de (Python, sohbet asistanı için). Bir kural değişince iki yerin de güncellenmesi gerekiyor. Bu tekrar riskli: biri güncellenip diğeri unutulursa yükleme ekranı ile sohbet farklı davranır.

Çözüm: kurallar yalnızca backend'de kalsın, n8n bunları HTTP ile çağırsın. Backend tarafı hazır ve testli. Aşağıdaki adımlar yalnızca n8n tarafında yapılacak.

## Hazır olan uç noktalar

n8n container'ı backend'e Docker ağı üzerinden `http://backend:8000` adresiyle ulaşır (`localhost` değil).

### `POST /api/check-pii`
```json
// istek
{ "text": "planın tüm metni" }
// cevap
{ "has_pii": true, "pii_types": ["telefon_numarasi"] }
```
`pii_types` değerleri n8n'dekiyle aynı: `tc_kimlik_no`, `telefon_numarasi`, `kisisel_eposta`. `kulup@agu.edu.tr` ve `@example.com` adresleri izinli.

### `POST /api/verify-citations`
```json
// istek (en fazla 50 alıntı)
{ "citations": [ { "article": "Madde 8(2)(f)", "quote": "..." } ] }
// cevap (citations aynı sırayla döner)
{
  "citations": [
    { "article": "Madde 8(2)(f)", "quote": "...", "verified": true, "article_ok": true, "found_in": null }
  ],
  "verified_count": 1, "unverified_count": 0, "article_mismatch_count": 0
}
```
- `verified`: alıntı yönergede birebir geçiyor mu. n8n'deki `verifyCitation()` ile aynı kural (Türkçe normalize, birebir eşleşme ya da 4 kelimelik parçaların %75'i).
- `article_ok` / `found_in` **yeni**: alıntı doğru, ama model yanlış madde numarası yazmışsa `article_ok: false` olur ve `found_in` alıntının gerçekte geçtiği maddeyi verir (ör. `"Madde 20"`). Sohbet testlerinde modelin bunu ara sıra yaptığını gördük; n8n şu an bunu yakalayamıyor.

## n8n'de yapılacak değişiklik

### 1. PII kontrolü
`PII Guardrail + Deterministik Kontrol` düğümünden **önce** bir **HTTP Request** düğümü ekleyin:
- Method: `POST`, URL: `http://backend:8000/api/check-pii`
- Body Content Type: JSON, gövde: `{{ { "text": <PDF metni + raw_plan_text> } }}`
- Ayarlar: **On Error → Stop Workflow**. Backend kapalıysa belge kontrolsüz olarak Gemini'ye gitmemeli.

Ardından Code düğümündeki "2. PII Guardrail" bölümünde regex'leri silip sonucu bu düğümden okuyun:
```js
const pii = $('PII Kontrolü (Backend)').first().json;
const piiTypes = pii.pii_types;
```
Boş girdi ve yönerge dosyası kontrolleriyle deterministik kurallar (14 gün, imzalar vb.) olduğu gibi kalır.

### 2. Alıntı doğrulama
`AI Agent` ile `Alinti Dogrulayici ve Birlestirici` arasında JSON ayrıştırma bugün Code düğümünde yapılıyor. En az değişiklikle:
1. `Alinti Dogrulayici ve Birlestirici` düğümünü ikiye bölün: ilk Code düğümü yalnızca Gemini çıktısını ayrıştırıp `flags` listesini üretsin.
2. Arasına bir **HTTP Request** düğümü ekleyin: `POST http://backend:8000/api/verify-citations`, gövde `{{ { "citations": $json.flags.map(f => ({ article: f.article, quote: f.quote })) } }}`, **On Error → Stop Workflow**.
3. İkinci Code düğümünde `verifyCitation()` ve `norm()` fonksiyonlarını silin. `citation_verified` değerini cevaptaki `citations[i].verified` alanından alın. İsterseniz `article_ok === false` olan bayraklara `citation_warning: "Alıntı doğru, ama " + found_in + " içinde geçiyor"` ekleyin.

### 3. Docker
`docker-compose.yml` içinde n8n servisine şunu ekleyin; backend ayakta olmadan n8n başlamasın:
```yaml
    depends_on:
      - backend
```

## Test
1. `docker compose up -d --build`
2. `data/scenarios` altındaki 4 senaryo PDF'ini arayüzden yükleyin. Sonuçlar bugünküyle aynı olmalı.
3. Kişisel veri içeren sentetik bir PDF yükleyin. İşlem "DURDURULDU" ile bitmeli.
4. Backend'i durdurun (`docker compose stop backend`) ve bir PDF yükleyin. İşlem hata ile durmalı, Gemini'ye gitmemeli.

Backend kurallarının testleri: `docker compose exec backend pytest -q`
