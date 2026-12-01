function renderNav() {
  const user = API.getUser();

  document.querySelectorAll('.guest-only').forEach(el => el.classList.toggle('d-none', !!user));
  document.querySelectorAll('.auth-only').forEach(el => el.classList.toggle('d-none', !user));
  const isModerator = !!user && ['moderator', 'admin'].includes(user.role);
  document.querySelectorAll('.moderator-only').forEach(el => el.classList.toggle('d-none', !isModerator));

  const nameEl = document.getElementById('navUserName');
  if (nameEl && user) {
    const fullName = `${user.first_name} ${user.last_name}`.trim();
    nameEl.textContent = fullName || user.email;
  }
}

async function logout() {
  try {
    await API.request('/auth/logout/', { method: 'POST' });
  } catch (e) {
    // даже если сервер не ответил, локально всё равно выходим
  }
  API.clearAuth();
  window.location.href = '/';
}

async function refreshNavBadge() {
  const badge = document.getElementById('navBadge');
  if (!badge || !API.getToken()) return;
  try {
    const stats = await API.request('/cabinet/stats/');
    badge.textContent = stats.unread_notifications;
    badge.classList.toggle('d-none', stats.unread_notifications === 0);
  } catch (err) {
    // токен недействителен: выходим локально
    if (err.status === 401) {
      API.clearAuth();
      renderNav();
    }
  }
}

document.addEventListener('DOMContentLoaded', () => {
  renderNav();
  refreshNavBadge();
  const logoutBtn = document.getElementById('logoutBtn');
  if (logoutBtn) logoutBtn.addEventListener('click', logout);
});