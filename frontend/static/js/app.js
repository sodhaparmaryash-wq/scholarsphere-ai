/* Shared UI behaviour: theme persistence, mobile sidebar, toasts, AJAX helpers */
(function () {
  const root = document.documentElement;
  const saved = localStorage.getItem('ss-theme') ||
    (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  function applyTheme(theme) {
    root.setAttribute('data-theme', theme);
    localStorage.setItem('ss-theme', theme);
    const btn = document.getElementById('themeToggle');
    if (btn) {
      btn.innerHTML = theme === 'dark'
        ? '<i class="bi bi-sun"></i>' : '<i class="bi bi-moon-stars"></i>';
    }
    if (window.ssCharts) window.ssCharts.forEach(c => c.destroy());
    window.ssCharts = [];
    document.dispatchEvent(new CustomEvent('ss-theme-changed'));
  }
  applyTheme(saved);

  document.addEventListener('DOMContentLoaded', function () {
    const toggle = document.getElementById('themeToggle');
    if (toggle) toggle.addEventListener('click', () =>
      applyTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'));

    const sidebar = document.getElementById('appSidebar');
    const backdrop = document.getElementById('sidebarBackdrop');
    const menuBtn = document.getElementById('sidebarToggle');
    function closeSidebar() { sidebar?.classList.remove('open'); backdrop?.classList.remove('show'); }
    if (menuBtn) menuBtn.addEventListener('click', () => {
      sidebar?.classList.toggle('open'); backdrop?.classList.toggle('show');
    });
    backdrop?.addEventListener('click', closeSidebar);

    const stack = document.getElementById('flashStack');
    if (stack) setTimeout(() => {
      stack.querySelectorAll('.alert').forEach(el => {
        const inst = bootstrap.Alert.getOrCreateInstance(el);
        if (inst) inst.close();
      });
    }, 6000);

    let overlay = document.getElementById('ssSpinner');
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.id = 'ssSpinner';
      overlay.className = 'spinner-overlay';
      overlay.innerHTML = '<div class="text-center text-white"><div class="spinner-border" role="status"></div><div class="mt-2">Working...</div></div>';
      document.body.appendChild(overlay);
    }
  });

  window.ssApi = async function (url, options = {}) {
    const opts = Object.assign({ headers: { 'Accept': 'application/json' } }, options);
    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body === 'object') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(url, opts);
    let data = null;
    try { data = await resp.json(); } catch (_) { data = { error: 'Invalid server response' }; }
    if (!resp.ok) throw new Error(data?.error || `Request failed (${resp.status})`);
    return data;
  };
  window.ssBusy = function (active) {
    document.getElementById('ssSpinner')?.classList.toggle('show', !!active);
  };
  window.ssToast = function (message, kind = 'success') {
    let stack = document.getElementById('ssLiveToasts');
    if (!stack) {
      stack = document.createElement('div');
      stack.id = 'ssLiveToasts';
      stack.className = 'toast-stack';
      document.body.appendChild(stack);
    }
    const el = document.createElement('div');
    el.className = `alert alert-${kind} alert-dismissible fade show shadow-sm`;
    el.innerHTML = `${message}<button type="button" class="btn-close" data-bs-dismiss="alert"></button>`;
    stack.appendChild(el);
    setTimeout(() => bootstrap.Alert.getOrCreateInstance(el)?.close(), 5000);
  };
})();
