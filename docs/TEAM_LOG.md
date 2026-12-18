# ClubCheck – Team Log

Her üye kendi çalışma günü için **kendi** satırını ekler. Başkası adına satır yazılmaz.
Bireysel katkı notu bu günlükten ve commit geçmişinden okunur.

| Tarih | Üye | Ne yapıldı (commit / dosya) | Alınan karar | Kullanılan yapay zekâ aracı | Kendim neyi kontrol ettim |
|---|---|---|---|---|---|
| 2026-11-01 | Onur Sel | Proposal + team charter (`AGU_ClubCheck_Project_Proposal_and_Team_Charter_1.pdf`) | Kapsamı kulüp etkinlik başvurusuyla sınırlamak; "uygundur" yerine "sorun bulunamadı, onay değildir" dili | Claude (metin taslağı) | Madde numaralarını ve alıntıları resmi yönerge PDF'inden kontrol ettim |
| 2026-12-18 | Onur Sel | Arayüz iyileştirmesi, `ui-polish` dalı (`frontend/ui.css`, `frontend/index.html`, commit 09e24fa) | Bulgunun kaynağı (kural motoru / Gemini) her kartta görünsün; doğrulanamayan alıntı ayrı ve uyarılı gösterilsin; analiz adımları sunucu yanıtına göre işaretlensin, tahmin edilmesin | Claude Code (kod yazımı) | Boş, analiz, sonuç, durdurma ve mobil ekranları tek tek inceledim |
| 2026-12-18 | Onur Sel | Round 1 görev dağılımı (4 iş paketi, brief bölümleri kişilere bağlandı) | Herkes ayrı dosyalarda ve kendi dalında çalışsın | Claude (taslak) | Dağılımı ödevdeki teslim listesi ve puanlama tablosuyla karşılaştırdım |
|  | Emre Şahin |  |  |  |  |
|  | Yusuf Serhat Pamuk |  |  |  |  |
| 2026-12-16 | Servet Kara | Geçmiş Kontroller paneli (`frontend/index.html`, commit 4ad70f9) | Geçmiş ve kararlar yalnızca tarayıcıda saklansın, sunucuya gitmesin | Claude Code (kod yazımı) | Sayfa yenilenince geçmişin ve kararların kaybolmadığını kontrol ettim |
| 2026-12-17 | Servet Kara | Yönerge Asistanı chatbot'u + FastAPI backend ve testleri (`backend/`, `frontend/chat.js`, commit c697e62) | Sohbet ayrı FastAPI servisinde çalışsın; yönergenin tamamı bağlam olsun (RAG yerine); kişisel veri Gemini'ye gitmeden engellensin; alıntılar yönergeden doğrulansın | Claude Code (kod ve testler); Gemini (chatbot modeli) | Chatbot'u tarayıcıda denedim, bulduğum hataları düzelttirdim; sohbeti farklı senaryolarla (konu dışı, prompt injection, kişisel veri vb.) ve 4 senaryo PDF'ini cevap anahtarıyla denettim |
