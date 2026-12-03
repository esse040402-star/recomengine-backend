// The redirect is only a hint. The server must exchange and verify the code.
export const SESSION_SIGNAL = 'recomengine-account-session-changed-v1';
export function readSignupCallback(location) {
  const query = new URLSearchParams(location.search);
  const hash = new URLSearchParams(location.hash.replace(/^#/, ''));
  const error = query.get('error_code') || hash.get('error_code') || query.get('error') || hash.get('error');
  if (error) return {error: '인증 링크가 만료되었거나 유효하지 않아요. 이미 인증했다면 직접 로그인해 주세요.'};
  const code = query.get('code');
  if (code) return {code};
  if (hash.get('access_token') || query.get('token_hash')) return {error: '기존 인증 링크입니다. 이메일 인증 후 직접 로그인해 주세요.'};
  return null;
}
export function cleanSignupCallback() {
  const url = new URL(window.location.href);
  for (const key of ['code','error','error_code','error_description','token_hash','type','access_token','refresh_token']) url.searchParams.delete(key);
  if (!url.hash.startsWith('#/')) url.hash = '';
  window.history.replaceState(null, '', url.pathname + url.search + url.hash);
}
export function notifyAccountSession() {
  try { localStorage.setItem(SESSION_SIGNAL, String(Date.now()) + ':' + Math.random()); } catch { /* focus-based session check remains available */ }
}
