(() => {
  const initPage = (page) => {
    if (!page || page.dataset.controlsReady === 'true') return;
    page._maintenanceIntervals?.forEach(window.clearInterval);
    page._maintenanceIntervals = [];
    page.dataset.controlsReady = 'true';
    const tabs = [...page.querySelectorAll('[data-maintenance-tab]')];
    const panels = [...page.querySelectorAll('[data-maintenance-panel]')];
    const activateTab = (name, focus = false) => {
      tabs.forEach((tab) => {
        const selected = tab.dataset.maintenanceTab === name;
        tab.setAttribute('aria-selected', String(selected));
        tab.tabIndex = selected ? 0 : -1;
        if (selected && focus) tab.focus();
      });
      panels.forEach((panel) => { panel.hidden = panel.dataset.maintenancePanel !== name; });
      updatePreview();
    };
    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => activateTab(tab.dataset.maintenanceTab));
      tab.addEventListener('keydown', (event) => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const next = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1
          : (index + (event.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length;
        activateTab(tabs[next].dataset.maintenanceTab, true);
      });
    });
    tabs.forEach((tab) => { tab.tabIndex = tab.getAttribute('aria-selected') === 'true' ? 0 : -1; });

    page.querySelectorAll('[data-character-count]').forEach((counter) => {
      const input = page.querySelector(`#${CSS.escape(counter.dataset.characterCount)}`);
      if (!input) return;
      const update = () => { counter.textContent = String(input.value.length); };
      input.addEventListener('input', update);
      update();
    });

    const updatePreview = () => {
      const panel = page.querySelector('[data-maintenance-panel]:not([hidden])');
      const titleInput = panel?.querySelector('input[name="title"]');
      const messageInput = panel?.querySelector('textarea[name="message"]');
      const previewTitle = page.querySelector('[data-preview-title]');
      const previewMessage = page.querySelector('[data-preview-message]');
      if (previewTitle) previewTitle.textContent = titleInput?.value.trim() || 'Maintenance update';
      if (previewMessage) previewMessage.textContent = messageInput?.value.trim() || 'We’ll let participants know what to expect.';
    };
    page.querySelectorAll('[data-maintenance-panel] input[name="title"], [data-maintenance-panel] textarea[name="message"]').forEach((input) => input.addEventListener('input', updatePreview));
    updatePreview();

    const scheduleStart = page.querySelector('#id_schedule_start_at');
    const scheduleEnd = page.querySelector('#id_schedule_end_at');
    const duration = page.querySelector('[data-maintenance-duration]');
    const updateDuration = () => {
      if (!duration || !scheduleStart?.value || !scheduleEnd?.value) {
        if (duration) duration.textContent = 'Choose a start and end to see the duration.';
        return;
      }
      const parseSiteDateTime = (value) => Date.parse(`${value}:00Z`);
      const minutes = Math.round((parseSiteDateTime(scheduleEnd.value) - parseSiteDateTime(scheduleStart.value)) / 60000);
      if (minutes <= 0) {
        duration.textContent = 'End time must be after the start time.';
        duration.dataset.invalid = 'true';
        return;
      }
      delete duration.dataset.invalid;
      const hours = Math.floor(minutes / 60);
      const remainder = minutes % 60;
      duration.textContent = `Duration: ${hours ? `${hours} hr${hours === 1 ? '' : 's'}` : ''}${hours && remainder ? ' ' : ''}${remainder ? `${remainder} min` : ''}`;
    };
    [scheduleStart, scheduleEnd].filter(Boolean).forEach((input) => input.addEventListener('input', updateDuration));
    updateDuration();

    page.querySelectorAll('[data-duration-start]').forEach((cell) => {
      const start = Date.parse(cell.dataset.durationStart);
      const end = Date.parse(cell.dataset.durationEnd);
      if (!Number.isFinite(start) || !Number.isFinite(end)) { cell.textContent = '—'; return; }
      const minutes = Math.max(0, Math.floor((end - start) / 60000));
      cell.textContent = `${Math.floor(minutes / 60) ? `${Math.floor(minutes / 60)}h ` : ''}${minutes % 60}m`;
    });

    const clock = page.querySelector('[data-local-clock]');
    if (clock) {
      const localTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
      const updateClock = () => { clock.textContent = localTime.format(new Date()); };
      updateClock();
      page._maintenanceIntervals.push(window.setInterval(updateClock, 30000));
      page.querySelector('.maintenance-timezone')?.setAttribute('title', `Your browser timezone: ${Intl.DateTimeFormat().resolvedOptions().timeZone}`);
    }

    const updateCountdowns = () => page.querySelectorAll('[data-live-countdown]').forEach((node) => {
      const seconds = Math.max(0, Math.floor((Date.parse(node.dataset.endAt) - Date.now()) / 1000));
      if (!Number.isFinite(seconds)) return;
      const hours = Math.floor(seconds / 3600);
      const minutes = Math.floor((seconds % 3600) / 60);
      node.textContent = hours ? `${hours}h ${minutes}m remaining` : `${minutes}m remaining`;
    });
    updateCountdowns();
    page._maintenanceIntervals.push(window.setInterval(updateCountdowns, 1000));

    const filter = page.querySelector('[data-maintenance-filter]');
    filter?.addEventListener('change', () => page.querySelectorAll('[data-maintenance-row]').forEach((row) => {
      row.hidden = filter.value !== 'all' && row.dataset.status !== filter.value;
    }));

    page.querySelector('[data-maintenance-go-to-create]')?.addEventListener('click', () => {
      page.querySelector('.maintenance-create-card')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      activateTab('start');
      page.querySelector('#id_start_title')?.focus({ preventScroll: true });
    });

    const dialog = page.querySelector('[data-maintenance-dialog]');
    const dialogTitle = dialog?.querySelector('#maintenance-dialog-title');
    const dialogImpact = dialog?.querySelector('[data-dialog-impact]');
    const confirmButton = dialog?.querySelector('[data-dialog-confirm]');
    let pendingForm = null;
    const closeDialog = () => { dialog?.close(); pendingForm = null; };
    page.addEventListener('submit', (event) => {
      const form = event.target.closest('form[data-maintenance-confirm]');
      if (!form || form.dataset.confirmed === 'true' || !dialog) return;
      event.preventDefault();
      pendingForm = form;
      dialogTitle.textContent = form.dataset.confirmTitle || 'Confirm maintenance change';
      dialogImpact.textContent = form.dataset.confirmImpact || form.dataset.maintenanceConfirm;
      dialog.showModal();
      confirmButton.focus();
    });
    dialog?.querySelector('[data-dialog-cancel]')?.addEventListener('click', closeDialog);
    dialog?.querySelector('.maintenance-dialog-close')?.addEventListener('click', closeDialog);
    confirmButton?.addEventListener('click', () => {
      if (!pendingForm) return;
      const form = pendingForm;
      form.dataset.confirmed = 'true';
      closeDialog();
      form.requestSubmit();
    });
  };

  initPage(document.querySelector('.maintenance-admin'));
  document.addEventListener('htmx:afterSwap', (event) => {
    if (event.detail.target?.id === 'maintenance-content') initPage(document.querySelector('#maintenance-content'));
  });
  document.addEventListener('htmx:beforeSwap', (event) => {
    if (event.detail.target?.id === 'maintenance-content') {
      event.detail.target._maintenanceIntervals?.forEach(window.clearInterval);
    }
    if (event.detail.xhr.status === 400) {
      event.detail.shouldSwap = true;
      event.detail.isError = false;
    }
  });
  document.addEventListener('htmx:beforeRequest', (event) => {
    event.detail.elt?.querySelectorAll('button[type="submit"]').forEach((button) => { button.disabled = true; });
  });
  document.addEventListener('htmx:afterRequest', (event) => {
    event.detail.elt?.querySelectorAll('button[type="submit"]').forEach((button) => { button.disabled = false; });
  });
  document.addEventListener('htmx:afterSwap', (event) => {
    if (event.detail.target?.id !== 'maintenance-content') return;
    const notice = document.querySelector('#maintenance-content .maintenance-feedback');
    const region = document.querySelector('.toast-region');
    if (!notice || !region) return;
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.setAttribute('role', 'status');
    const text = document.createElement('p');
    text.textContent = notice.textContent.trim();
    toast.append(text);
    region.append(toast);
    window.setTimeout(() => toast.remove(), 6000);
  });
  const showErrorToast = (message) => {
    const region = document.querySelector('.toast-region');
    if (!region) return;
    const toast = document.createElement('div');
    toast.className = 'toast';
    toast.dataset.kind = 'error';
    toast.setAttribute('role', 'alert');
    const text = document.createElement('p');
    text.textContent = message;
    toast.append(text);
    region.append(toast);
    window.setTimeout(() => toast.remove(), 7000);
  };
  document.addEventListener('htmx:sendError', () => showErrorToast('Could not reach the server. Check your connection and try again.'));
  document.addEventListener('htmx:responseError', (event) => {
    if (event.detail.xhr.status !== 400) showErrorToast('The maintenance change could not be saved. Please try again.');
  });
})();
