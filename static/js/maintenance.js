(() => {
  if (document.body.classList.contains('dashboard-body')) return;
  const target = document.getElementById('maintenance-live-notice');
  if (!target) return;
  const statusUrl = document.body.dataset.maintenanceStatusUrl || '/maintenance/status/';
  const keyFor = (node) => node?.dataset.maintenanceWindow
    ? `maintenance-dismissed:${node.dataset.maintenanceWindow}:${node.dataset.maintenanceUpdated}`
    : null;
  const applyDismissal = () => {
    const node = target.firstElementChild;
    const key = keyFor(node);
    if (key && sessionStorage.getItem(key)) node.hidden = true;
  };
  const updateCountdowns = () => {
    target.querySelectorAll('[data-maintenance-countdown]').forEach((node) => {
      const seconds = Math.max(0, Math.floor((Date.parse(node.dataset.endAt) - Date.now()) / 1000));
      if (!Number.isFinite(seconds)) return;
      const hours = Math.floor(seconds / 3600);
      const minutes = Math.floor((seconds % 3600) / 60);
      node.textContent = hours ? `Expected end in ${hours}h ${minutes}m` : `Expected end in ${minutes}m`;
    });
  };
  const poll = async () => {
    try {
      const response = await fetch(statusUrl, {
        credentials: 'same-origin',
        headers: { Accept: 'text/html', 'X-Maintenance-Poll': '1' },
        cache: 'no-store',
      });
      if (response.ok) {
        target.innerHTML = await response.text();
        applyDismissal();
        updateCountdowns();
      }
    } catch (_) { /* The next poll retries if the connection returns. */ }
  };
  target.addEventListener('click', (event) => {
    if (!event.target.closest('.maintenance-dismiss')) return;
    const key = keyFor(event.target.closest('[data-maintenance-window]'));
    if (key) sessionStorage.setItem(key, '1');
    event.target.closest('[data-maintenance-window]').hidden = true;
  });
  applyDismissal();
  updateCountdowns();
  window.setInterval(updateCountdowns, 1000);
  window.setInterval(poll, 30000);
  document.addEventListener('htmx:beforeSwap', (event) => {
    if (event.detail.xhr.status === 503) {
      event.detail.target = target;
      event.detail.shouldSwap = true;
      event.detail.isError = false;
      event.detail.swapOverride = 'innerHTML';
    }
  });
})();
