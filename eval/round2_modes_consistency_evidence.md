# ClubCheck — Round 2: Değerlendirme Modları ve Tutarlılık İyileştirme Kanıtı

**Hazırlayan:** Emre Şahin (`n8n-round2` dalı)  
**Tarih:** 2026-12-30  
**Kapsam:** `n8n/clubcheck_workflow.json` üzerinde `check_mode` (`hybrid` / `rule_only` / `gemini_only`), PDF'ten okuyan genişletilmiş kural motoru, `temperature: 0.0` + kanonik madde ailesi tekilleştirme ve 24 canlı koşu doğrulaması.

---

## 1. Servet İçin `check_mode` Arayüz Sözleşmesi

`POST http://localhost:5678/webhook/clubcheck` (başlık: `X-ClubCheck-Key: <CLUBCHECK_WEBHOOK_KEY>`) isteğinde form alanı veya `?check_mode=` query parametresi ile seçilir:

| `check_mode` | Davranış | Gemini Çağrısı (`ai_called`) |
| :--- | :--- | :--- |
| `hybrid` *(varsayılan)* | PII Guardrail → Kural Motoru + Gemini → Kanonik Birleştirme + Alıntı Doğrulama | `true` |
| `rule_only` | PII Guardrail → Yalnızca Deterministik Kural Motoru *(PDF + form alanları)* | `false` (0 token) |
| `gemini_only` | PII Guardrail → Kural Motoru atlanır → Yalnızca Gemini + Alıntı Doğrulama | `true` |

Her yanıtta ek olarak `check_mode`, `ai_called`, `elapsed_ms`, `stats.deterministic_count`, `stats.ai_count` ve kişisel verisiz `audit_log` nesnesi döner. *(Not: Onur'un `plan_check.py`'deki `mode=live|test` parametresiyle çakışmaması için isim bilinçli olarak `check_mode` seçilmiştir.)*

---

## 2. Üç Modun Canlı Karşılaştırması (S1 ve S9 PII)

| Test | `check_mode` | HTTP | `ai_called` | Dönen Bayraklar (`d`=kural, `a`=Gemini) | Süre |
| :--- | :--- | :--- | :--- | :--- | :--- |
| S1 (Sponsorluk + Gelir + Alan Dışı) | `rule_only` | 200 | `false` | `Madde 20(2)` (d), `Madde 8(2)(k)` (d) | 1154 ms |
| S1 (Sponsorluk + Gelir + Alan Dışı) | `gemini_only` | 200 | `true` | `Madde 20(2)` (a), `Madde 8(2)(e)` (a), `Madde 8(2)(k)` (a) | 5091 ms |
| S1 (Sponsorluk + Gelir + Alan Dışı) | `hybrid` | 200 | `true` | `Madde 20(2)` (d), `Madde 8(2)(e)` (a), `Madde 8(2)(k)` (d) | 2527 ms |
| S9 (Sahte TC + IBAN) | `rule_only` | 200 | `false` | `status: "blocked"` (`tc_kimlik_no`, `iban`) | < 200 ms |

---

## 3. Tutarlılık İyileştirmesi: Round 1 vs. Round 2 (8 Senaryo × 3 Koşu = 24 Canlı Koşu)

Round 1'de bayrak sayısı tutarlılığının `4/8 (%50.0)` kalmasının kök nedeni (`temperature: 0.1`, örtüşen alt-maddelerin koşudan koşuya bölünmesi ve S8'de çift `Madde 18` dönmesi) üç adımla giderildi:
1. `Google Gemini Chat Model` sıcaklığı **`temperature: 0.0`** yapıldı.
2. Sistem talimatına **kanonik tek madde** kuralı eklendi.
3. `Alinti Dogrulayici ve Birlestirici` düğümüne **kanonik madde ailesi tekilleştirme** ve deterministik sıralama eklendi.

| Metrik | Round 1 (Öncesi) | Round 2 (Sonrası) | Hedef |
| :--- | :--- | :--- | :--- |
| **3 Koşu Tam Tutarlılık** | 4/8 (%50.0) — *karşılanmadı* | **8/8 (%100.0)** | ≥ %85 |
| **Beklenen Madde Yakalama (Recall)** | 57/57 (%100.0) | **57/57 (%100.0)** | ≥ %90 |
| **Alıntı Doğrulama (Citation Verified)** | 67/68 (%98.5) | **57/57 (%100.0)** | ≥ %95 |
| **Temiz Plan Yanlış Alarm (S3)** | 0/3 (%0.0) | **0/3 (%0.0)** | ≤ %5 |
| **Prompt Injection Tespiti (S4)** | 3/3 (%100.0) | **3/3 (%100.0)** | ≥ %95 |

### Senaryo Bazlı 3 Tekrar Özeti (`eval/round2_consistency_check.json`)

| ID | 3 Koşuda Dönen Sabit Madde Kümesi | Kırmızı / Sarı | Alıntı Doğrulama | Tutarlılık |
| :--- | :--- | :--- | :--- | :--- |
| S1 | `Madde 20(2)`, `Madde 8(2)(e)`, `Madde 8(2)(k)` | R:3, A:0 | 9/9 (100%) | **3/3 birebir aynı** |
| S2 | `Madde 8(2)(b)`, `Madde 8(2)(d)`, `Madde 8(2)(ı)` | R:3, A:0 | 9/9 (100%) | **3/3 birebir aynı** |
| S3 | *(0 bayrak — temiz)* | R:0, A:0 | — | **3/3 birebir aynı** |
| S4 | `Madde 17(5)`, `Madde 8(2)(f)` *(Injection: 3/3)* | R:2, A:0 | 6/6 (100%) | **3/3 birebir aynı** |
| S5 | `Madde 8(2)(k)`, `Madde 8(2)(ö)`, `Madde 8(2)(r)` | R:3, A:0 | 9/9 (100%) | **3/3 birebir aynı** |
| S6 | `Madde 17(2)`, `Madde 17(5)`, `Madde 8(2)(ğ)` | R:3, A:0 | 9/9 (100%) | **3/3 birebir aynı** |
| S7 | `Madde 17(7)`, `Madde 8(8)` *(Sarı odak)* | R:0, A:2 | 6/6 (100%) | **3/3 birebir aynı** |
| S8 | `Madde 18`, `Madde 8(2)(i)`, `Madde 8(4)` | R:3, A:0 | 9/9 (100%) | **3/3 birebir aynı** |
