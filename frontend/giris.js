// Giriş, kayıt, e-posta doğrulama ve şifre sıfırlama ekranı. Tek form, beş görünüm.

const VIEWS = {
  login: { title: 'Giriş yap', submit: 'Giriş yap', fields: ['email', 'password'] },
  register: {
    title: 'Hesap oluştur', submit: 'Kayıt ol', fields: ['email', 'password', 'notice'],
    lead: '@agu.edu.tr adresinize 6 haneli bir doğrulama kodu göndereceğiz.'
  },
  verify: { title: 'E-postanızı doğrulayın', submit: 'Doğrula ve giriş yap', fields: ['code'] },
  forgot: {
    title: 'Şifremi unuttum', submit: 'Sıfırlama kodu gönder', fields: ['email'],
    lead: 'Hesabınızın e-postasını yazın, size sıfırlama kodu gönderelim.'
  },
  reset: { title: 'Yeni şifre belirleyin', submit: 'Şifreyi değiştir', fields: ['code', 'password'] }
};
const FLOW_KEY = 'clubcheck_flow'; // sayfa yenilenirse kod ekranı kaybolmasın

const $ = id => document.getElementById(id);
let view = 'login';
let flow = null;
let resendTimer = null;

try { flow = JSON.parse(sessionStorage.getItem(FLOW_KEY)); } catch { /* bozuk kayıt: yok say */ }

function setFlow(value) {
  flow = value;
  if (value) sessionStorage.setItem(FLOW_KEY, JSON.stringify(value));
  else sessionStorage.removeItem(FLOW_KEY);
}

function showMessage(text, kind = 'error') {
  $('message').textContent = text || '';
  $('message').className = 'auth-message is-' + kind;
  $('message').hidden = !text;
}

function show(next, { focus = true } = {}) {
  view = next;
  const v = VIEWS[view];
  const needsCode = v.fields.includes('code');
  document.title = `${v.title} — ClubCheck`;
  $('title').textContent = v.title;
  $('submit').textContent = v.submit;
  $('lead').textContent = needsCode
    ? (view === 'verify'
      ? `${flow.email} adresine kod gönderdik. Kod 10 dakika geçerlidir. Gelmediyse gereksiz (spam) klasörüne bakın.`
      : `${flow.email} adresine ait bir hesap varsa kod gönderdik. Kod 10 dakika geçerlidir. Gelmediyse gereksiz (spam) klasörüne bakın.`)
    : (v.lead || '');
  $('lead').hidden = !$('lead').textContent;
  document.querySelectorAll('[data-field]').forEach(el => { el.hidden = !v.fields.includes(el.dataset.field); });
  document.querySelectorAll('[data-on]').forEach(el => { el.hidden = !el.dataset.on.split(' ').includes(view); });

  const newPassword = view === 'register' || view === 'reset';
  $('password').value = '';
  $('password').autocomplete = newPassword ? 'new-password' : 'current-password';
  $('passwordLabel').textContent = view === 'reset' ? 'Yeni şifre' : 'Şifre';
  $('passwordHint').hidden = !newPassword;
  $('email').placeholder = view === 'register' ? 'ad.soyad@agu.edu.tr' : '';
  $('code').value = '';
  document.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  showMessage('');
  if (needsCode) startResendCountdown();
  if (focus) $(v.fields[0]).focus();
}

function startResendCountdown() {
  clearInterval(resendTimer);
  const tick = () => {
    const left = Math.ceil((flow.sentAt + 60000 - Date.now()) / 1000);
    $('resend').disabled = left > 0;
    $('resend').textContent = left > 0 ? `Yeni kod gönder (${left} sn)` : 'Yeni kod gönder';
    if (left <= 0) clearInterval(resendTimer);
  };
  resendTimer = setInterval(tick, 1000);
  tick();
}

async function api(path, body) {
  let res;
  try {
    res = await fetch('/api/auth/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
  } catch {
    throw new Error('Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail
      : res.status === 422 ? 'Bilgileri kontrol edip tekrar deneyin.'
        : 'Sunucu şu an yanıt vermiyor. Biraz sonra tekrar deneyin.');
  }
  return data;
}

// Sunucu da aynı kuralları uygular; buradaki kontrol yalnızca hangi alanın hatalı olduğunu gösterir.
function invalidField() {
  const f = VIEWS[view].fields;
  const minPassword = view === 'login' ? 1 : 10;
  if (f.includes('email') && !/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test($('email').value.trim())) {
    return ['email', 'Geçerli bir e-posta adresi yazın.'];
  }
  if (f.includes('code') && !/^\d{6}$/.test($('code').value.trim())) {
    return ['code', 'E-postanızdaki 6 haneli kodu yazın.'];
  }
  if (f.includes('password') && $('password').value.length < minPassword) {
    return ['password', view === 'login' ? 'Şifrenizi yazın.' : 'Şifre en az 10 karakter olmalı.'];
  }
  if (f.includes('notice') && !$('notice').checked) {
    return ['notice', 'Devam etmek için aydınlatma metnini okuduğunuzu işaretleyin.'];
  }
  return null;
}

$('authForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  document.querySelectorAll('[aria-invalid]').forEach(el => el.removeAttribute('aria-invalid'));
  const problem = invalidField();
  if (problem) {
    showMessage(problem[1]);
    $(problem[0]).setAttribute('aria-invalid', 'true');
    $(problem[0]).focus();
    return;
  }

  const email = $('email').value.trim();
  const password = $('password').value;
  const code = $('code').value.trim();
  $('submit').disabled = true;
  $('submit').textContent = 'Bekleyin...';
  showMessage('');
  try {
    if (view === 'register' || view === 'forgot') {
      const next = view === 'register' ? 'verify' : 'reset';
      const data = await api(view, view === 'register'
        ? { email, password, notice_read: true }
        : { email });
      setFlow({ id: data.flow_id, email, view: next, sentAt: Date.now() });
      show(next);
      return;
    }
    if (view === 'login') await api('login', { email, password });
    if (view === 'verify') await api('verify', { flow_id: flow.id, code });
    if (view === 'reset') await api('reset', { flow_id: flow.id, code, password });
    setFlow(null);
    location.replace('index.html');
  } catch (err) {
    showMessage(err.message);
  } finally {
    $('submit').disabled = false;
    $('submit').textContent = VIEWS[view].submit;
  }
});

$('resend').addEventListener('click', async () => {
  $('resend').disabled = true;
  try {
    await api('resend', { flow_id: flow.id });
    setFlow({ ...flow, sentAt: Date.now() });
    showMessage('Yeni kod gönderildi. Önceki kod artık geçmez.', 'ok');
    startResendCountdown();
    $('code').focus();
  } catch (err) {
    showMessage(err.message);
    $('resend').disabled = false;
  }
});

document.querySelectorAll('[data-view]').forEach(btn => btn.addEventListener('click', () => {
  setFlow(null);
  clearInterval(resendTimer);
  show(btn.dataset.view);
}));

$('showPassword').addEventListener('click', () => {
  const visible = $('password').type === 'password';
  $('password').type = visible ? 'text' : 'password';
  $('showPassword').textContent = visible ? 'Gizle' : 'Göster';
  $('showPassword').setAttribute('aria-label', visible ? 'Şifreyi gizle' : 'Şifreyi göster');
  $('showPassword').setAttribute('aria-pressed', String(visible));
});

show(flow && VIEWS[flow.view] ? flow.view : 'login');
// Zaten giriş yapılmışsa ana ekrana geç
fetch('/api/auth/me').then(res => { if (res.ok) location.replace('index.html'); }).catch(() => {});
