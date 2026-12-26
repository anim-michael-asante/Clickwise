(() => {
  const bell = document.querySelector('[data-notification-bell]');
  const panel = document.querySelector('[data-notification-panel]');

  const closePanel = (returnFocus = false) => {
    if (!bell || !panel) return;
    panel.hidden = true;
    bell.setAttribute('aria-expanded', 'false');
    if (returnFocus) bell.focus();
  };

  bell?.addEventListener('click', () => {
    if (!panel) return;
    const open = bell.getAttribute('aria-expanded') !== 'true';
    bell.setAttribute('aria-expanded', String(open));
    panel.hidden = !open;
  });

  document.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (panel && !panel.hidden && target && !target.closest('.notification-bell-wrap')) {
      closePanel();
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && panel && !panel.hidden) closePanel(true);
  });

  const showUnreadCount = (count) => {
    document.querySelectorAll('[data-notification-bell]').forEach((button) => {
      button.setAttribute('aria-label', count ? `Notifications, ${count} unread` : 'Notifications');
    });
    document.querySelectorAll('[data-notification-badge]').forEach((badge) => {
      badge.hidden = count === 0;
      badge.textContent = count > 9 ? '9+' : String(count);
    });
    document.querySelectorAll('[data-notification-count]').forEach((label) => {
      label.hidden = count === 0;
      label.textContent = count ? `(${count})` : '';
    });
    document.querySelectorAll('[data-notification-unread-total]').forEach((label) => {
      label.textContent = String(count);
    });
  };

  document.querySelectorAll('[data-notifications-mark-all]').forEach((form) => {
    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      const submit = form.querySelector('button[type="submit"]');
      if (submit) submit.disabled = true;
      try {
        const response = await fetch(form.action, {
          method: 'POST',
          body: new FormData(form),
          credentials: 'same-origin',
          headers: {
            'HX-Request': 'true',
            'X-CSRFToken': form.querySelector('[name="csrfmiddlewaretoken"]')?.value || '',
          },
        });
        if (!response.ok) throw new Error('Could not mark notifications as read.');
        showUnreadCount(0);
        document.querySelectorAll('.notification-row.is-unread').forEach((row) => row.classList.remove('is-unread'));
        document.querySelectorAll('.notification-unread-dot').forEach((dot) => dot.remove());
        document.querySelectorAll('[data-notifications-mark-all] button[type="submit"]').forEach((button) => { button.disabled = true; });
      } catch {
        if (submit) submit.disabled = false;
        form.submit();
      }
    });
  });
})();
