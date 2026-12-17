// Yönerge Asistanı (chatbot): backend /api/chat ile konuşur.
// index.html'deki ana betikten SONRA yüklenmeli (lastReport, escapeHtml vb. orada).

const CHAT_URL = 'http://localhost:8000/api/chat';
const CHAT_KEY = 'clubcheck_chat';
const CHAT_LIMIT = 40;
const CHAT_SUGGESTIONS = [
  'Etkinlik başvurusunu kaç gün önce yapmalıyım?',
  'Sponsorluk almak için kimin onayı gerekir?',
  'Faaliyet raporunu ne zaman göndermeliyim?',
  'Rektörlük onayı gelmeden duyuru yapabilir miyiz?'
];
const chatPanel = document.getElementById('chatPanel');
const chatMessages = document.getElementById('chatMessages');
const chatText = document.getElementById('chatText');
const chatSend = document.getElementById('chatSend');

function loadChat() {
  try {
    const list = JSON.parse(localStorage.getItem(CHAT_KEY));
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function saveChat(list) {
  localStorage.setItem(CHAT_KEY, JSON.stringify(list.slice(-CHAT_LIMIT)));
}

function toggleChat() {
  chatPanel.hidden = !chatPanel.hidden;
  if (!chatPanel.hidden) {
    updateChatContext();
    renderChat();
    chatText.focus();
  }
}

function clearChat() {
  if (!confirm('Sohbet geçmişi silinsin mi?')) return;
  localStorage.removeItem(CHAT_KEY);
  renderChat();
}

function hasOpenReport() {
  return lastReport && lastReport.status !== 'blocked';
}

let chatContextReport = null;

function updateChatContext() {
  const box = document.getElementById('chatContext');
  // Farklı bir rapor açıldıysa kutu işaretsiz başlasın; yeni rapor kullanıcı seçmeden gönderilmesin
  if (lastReport !== chatContextReport) {
    chatContextReport = lastReport;
    document.getElementById('chatUseReport').checked = false;
  }
  box.hidden = !hasOpenReport();
  if (hasOpenReport()) {
    document.getElementById('chatContextText').textContent =
      `Açık raporu bağlama ekle: ${lastReport.file_name || 'Belge'}`;
  }
}

function renderCitations(citations) {
  if (!citations || citations.length === 0) return '';
  return citations.map(c => `
    <div class="chat-cite">
      <div class="chat-cite-head">
        <span>📌 ${escapeHtml(c.article)}</span>
        ${!c.verified
          ? '<span class="badge b-unver">⚠ Doğrulanamadı</span>'
          : c.article_ok === false
            ? `<span class="badge b-warn" title="Alıntı yönergede geçiyor ama belirtilen maddede değil">⚠ Alıntı ${escapeHtml(c.found_in || 'başka maddede')} içinde</span>`
            : '<span class="badge b-ver">✓ Alıntı doğrulandı</span>'}
      </div>
      <div class="chat-cite-quote">“${escapeHtml(c.quote)}”</div>
    </div>
  `).join('');
}

function renderChat(pending = false) {
  const list = loadChat();
  let html = '';
  if (list.length === 0) {
    html = `<div class="chat-empty">Merhaba! AGÜ Öğrenci Kulüpleri Yönergesi hakkında soru sorabilirsiniz. Her cevap ilgili maddeye ve yönergeden birebir alıntıya dayanır.</div>`;
  }
  html += list.map(m => {
    if (m.role === 'user') {
      return `
        <div class="chat-msg user">${escapeHtml(m.content)}</div>
        ${m.withReport ? '<div class="chat-tag">📎 rapor bağlamıyla</div>' : ''}
      `;
    }
    return `
      <div class="chat-msg bot ${m.status === 'blocked' ? 'blocked' : ''} ${m.status === 'error' ? 'error' : ''}">
        <div class="chat-text">${escapeHtml(m.content)}</div>
        ${renderCitations(m.citations)}
      </div>
    `;
  }).join('');
  if (pending) html += `<div class="chat-msg bot pending"><span class="spinner dark"></span> Yönerge inceleniyor...</div>`;
  chatMessages.innerHTML = html;
  chatMessages.scrollTop = chatMessages.scrollHeight;
  updateChatContext();

  document.getElementById('chatSuggestions').innerHTML = list.length === 0
    ? CHAT_SUGGESTIONS.map(s => `<button type="button" onclick="sendChat(this.textContent)">${escapeHtml(s)}</button>`).join('')
    : '';
}

async function sendChat(text) {
  text = (text || '').trim();
  if (!text || chatSend.disabled) return;

  const useReport = hasOpenReport() && document.getElementById('chatUseReport').checked;

  // Modele geri gönderilmeyenler: gizlenmiş (kişisel veri içeren) mesajlar, hata mesajları
  // ve rapor bağlamı kapalıyken, rapor bağlamıyla yapılmış önceki konuşmalar
  const history = loadChat()
    .filter(m => !m.hidden && m.status !== 'error' && (useReport || !m.withReport))
    .slice(-6)
    .map(m => ({ role: m.role, content: m.content }));

  const list = loadChat();
  list.push({ role: 'user', content: text, withReport: useReport });
  saveChat(list);
  chatText.value = '';
  chatSend.disabled = true;
  renderChat(true);

  try {
    const res = await fetch(CHAT_URL, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, history, report: useReport ? lastReport : null })
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : `HTTP ${res.status}`);

    const updated = loadChat();
    if (data.status === 'blocked' && data.pii_source === 'message') {
      // Kişisel veriyi tarayıcıda da saklama (yalnızca kişisel veri bu mesajdaysa)
      const last = updated[updated.length - 1];
      last.content = '[Kişisel veri içerdiği için gizlendi]';
      last.hidden = true;
    }
    updated.push({
      role: 'assistant',
      content: data.answer,
      citations: data.citations || [],
      status: data.status,
      withReport: useReport
    });
    saveChat(updated);
    renderChat();
  } catch (err) {
    // fetch'in kendisi başarısız olduysa (TypeError) backend'e hiç ulaşılamamıştır;
    // aksi halde backend cevap vermiştir ve kendi hata mesajı gösterilir
    const unreachable = err instanceof TypeError;
    const updated = loadChat();
    updated.push({
      role: 'assistant',
      status: 'error',
      content: unreachable
        ? "Asistan sunucusuna ulaşılamadı. Backend'in çalıştığından emin olun (docker compose up -d)."
        : err.message
    });
    saveChat(updated);
    renderChat();
  } finally {
    chatSend.disabled = false;
    chatText.focus();
  }
}

document.getElementById('chatForm').addEventListener('submit', (e) => {
  e.preventDefault();
  sendChat(chatText.value);
});
