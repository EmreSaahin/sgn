// Ana sayfanın oturum kontrolü ve hesap menüsü. history.js ve chat.js'ten ÖNCE yüklenmeli.

let currentUser = null;

function goToLogin() {
  location.replace('giris.html');
}

// Geçmiş ve sohbet tarayıcıda hesap başına ayrı saklanır; aynı bilgisayarı kullanan
// ikinci kişi birincinin raporlarını görmez.
function userKey(name) {
  return currentUser ? `${name}_${currentUser.id}` : `${name}_none`;
}

// Oturum bittiyse giriş ekranına götüren fetch
async function apiFetch(url, options) {
  const res = await fetch(url, options);
  if (res.status === 401) {
    goToLogin();
    throw new Error('Oturumunuz sona erdi. Giriş ekranına yönlendiriliyorsunuz.');
  }
  return res;
}

async function startSession() {
  try {
    const res = await fetch('/api/auth/me');
    if (res.status === 401) return goToLogin();
    if (!res.ok) throw new Error();
    currentUser = await res.json();
  } catch {
    document.body.textContent = 'ClubCheck sunucusuna ulaşılamadı. Servislerin çalıştığından emin olup sayfayı yenileyin.';
    document.body.style.padding = '32px';
    document.documentElement.classList.remove('auth-pending');
    return;
  }
  document.getElementById('accountEmail').textContent = currentUser.email;
  renderHistory();
  document.documentElement.classList.remove('auth-pending');
}

document.getElementById('logoutBtn').addEventListener('click', async () => {
  try {
    const res = await fetch('/api/auth/logout', { method: 'POST' });
    if (!res.ok) throw new Error();
    goToLogin();
  } catch {
    alert('Çıkış yapılamadı. Tekrar deneyin.');
  }
});

const deleteDialog = document.getElementById('deleteDialog');
const deleteError = document.getElementById('deleteError');

document.getElementById('deleteBtn').addEventListener('click', () => {
  document.getElementById('deletePassword').value = '';
  deleteError.hidden = true;
  deleteDialog.showModal();
});
document.getElementById('deleteCancel').addEventListener('click', () => deleteDialog.close());
document.getElementById('deleteForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  try {
    const res = await apiFetch('/api/auth/delete-account', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: document.getElementById('deletePassword').value })
    });
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(typeof data.detail === 'string' ? data.detail : 'Şifrenizi yazıp tekrar deneyin.');
    }
    ['clubcheck_history', 'clubcheck_chat'].forEach(name => localStorage.removeItem(userKey(name)));
    goToLogin();
  } catch (err) {
    deleteError.textContent = err instanceof TypeError ? 'Sunucuya ulaşılamadı. Tekrar deneyin.' : err.message;
    deleteError.hidden = false;
  }
});

document.addEventListener('click', (e) => {
  const menu = document.getElementById('account');
  if (!menu.contains(e.target)) menu.open = false;
});
document.addEventListener('DOMContentLoaded', startSession);
