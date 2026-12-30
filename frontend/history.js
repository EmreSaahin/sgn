// Geçmiş paneli: son 20 kontrol, tarayıcıda (localStorage) saklanır.
// index.html'deki ana betikten SONRA yüklenmeli (renderReport, escapeHtml vb. orada).

const HISTORY_LIMIT = 20;
let currentHistoryId = null;

function loadHistory() {
  try {
    const list = JSON.parse(localStorage.getItem(userKey('clubcheck_history')));
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function saveHistory(list) {
  localStorage.setItem(userKey('clubcheck_history'), JSON.stringify(list.slice(0, HISTORY_LIMIT)));
  renderHistory();
}

function addToHistory(report) {
  const entry = {
    id: Date.now().toString(36),
    savedAt: new Date().toISOString(),
    report,
    decisions: {}
  };
  currentHistoryId = entry.id;
  saveHistory([entry, ...loadHistory()]);
}

function updateHistoryDecisions() {
  if (!currentHistoryId) return;
  const list = loadHistory();
  const entry = list.find(e => e.id === currentHistoryId);
  if (!entry) return;
  entry.decisions = { ...humanDecisions };
  saveHistory(list);
}

function openHistory(id) {
  const entry = loadHistory().find(e => e.id === id);
  if (!entry) return;
  currentHistoryId = id;
  humanDecisions = { ...entry.decisions };
  renderReport(entry.report);
  renderHistory();
  resultPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function clearHistory() {
  if (!confirm('Tüm geçmiş kontroller ve kararlar silinsin mi?')) return;
  localStorage.removeItem(userKey('clubcheck_history'));
  currentHistoryId = null;
  renderHistory();
}

function historyStatus(entry) {
  const r = entry.report || {};
  if (r.status === 'blocked') return { cls: 'h-red', text: '⛔ Durduruldu' };
  const flags = Array.isArray(r.flags) ? r.flags : [];
  if (flags.length === 0) return { cls: 'h-green', text: '🟢 Temiz' };
  const red = flags.filter(f => f.severity === 'red').length;
  const amber = flags.length - red;
  const parts = [];
  if (red) parts.push(`🔴 ${red}`);
  if (amber) parts.push(`🟡 ${amber}`);
  return { cls: red ? 'h-red' : 'h-amber', text: parts.join(' ') + ' bayrak' };
}

function renderHistory() {
  const box = document.getElementById('historyList');
  const list = loadHistory();
  document.getElementById('historyClear').style.display = list.length ? 'inline-block' : 'none';

  if (list.length === 0) {
    box.innerHTML = '<div class="history-empty">Henüz kontrol yapılmadı.</div>';
    return;
  }

  box.innerHTML = list.map(entry => {
    const r = entry.report || {};
    const flagCount = Array.isArray(r.flags) ? r.flags.length : 0;
    const decided = Object.keys(entry.decisions || {}).length;
    const st = historyStatus(entry);
    const date = new Date(entry.savedAt).toLocaleString('tr-TR', {
      day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'
    });
    const review = r.status === 'blocked' || flagCount === 0
      ? ''
      : `<span class="h-review ${decided === flagCount ? 'done' : ''}">✓ ${decided}/${flagCount} karar</span>`;
    return `
      <button type="button" class="history-item ${entry.id === currentHistoryId ? 'active' : ''}" onclick="openHistory('${entry.id}')">
        <div class="h-name">📄 ${escapeHtml(r.file_name || 'Belge')}</div>
        <div class="h-meta">
          <span>${date}</span>
          <span class="h-status ${st.cls}">${st.text}</span>
          ${review}
        </div>
      </button>
    `;
  }).join('');
}

// İlk çizim, kullanıcı belli olunca auth.js tarafından yapılır.
