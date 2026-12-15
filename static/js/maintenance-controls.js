(() => {
  const initPage = (page) => {
    if (!page || page.dataset.controlsReady === 'true') return;
    page._maintenanceIntervals?.forEach(window.clearInterval);
    page._maintenanceIntervals = [];
    page.dataset.controlsReady = 'true';
    page.querySelectorAll('[data-character-count]').forEach((counter) => {
      const input = page.querySelector(`#${CSS.escape(counter.dataset.characterCount)}`);
      if (!input) return;
      const update = () => { counter.textContent = String(input.value.length); };
      input.addEventListener('input', update);
      update();
    });

    const updatePreview = () => {
      const scheduleForm = page.querySelector('[data-schedule-form]');
      const titleInput = scheduleForm?.querySelector('input[name="title"]');
      const messageInput = scheduleForm?.querySelector('textarea[name="message"]');
      const previewTitle = page.querySelector('[data-preview-title]');
      const previewMessage = page.querySelector('[data-preview-message]');
      if (previewTitle) previewTitle.textContent = titleInput?.value.trim() || '';
      if (previewMessage) previewMessage.textContent = messageInput?.value.trim() || 'Title and message appear here.';
    };
    page.querySelectorAll('[data-schedule-form] input[name="title"], [data-schedule-form] textarea[name="message"]').forEach((input) => input.addEventListener('input', updatePreview));
    updatePreview();

    const scheduleStart = page.querySelector('#id_schedule_start_at');
    const scheduleEnd = page.querySelector('#id_schedule_end_at');
    const duration = page.querySelector('[data-maintenance-duration]');
    const parseSiteDateTime = (value, timeZone) => {
      const match = value?.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
      if (!match) return null;
      const target = Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]), Number(match[4]), Number(match[5]));
      let epoch = target;
      const formatter = new Intl.DateTimeFormat('en-US', {
        timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
      });
      for (let i = 0; i < 4; i += 1) {
        const parts = Object.fromEntries(formatter.formatToParts(new Date(epoch)).map((part) => [part.type, part.value]));
        const represented = Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day), Number(parts.hour), Number(parts.minute));
        const adjustment = target - represented;
        epoch += adjustment;
        if (!adjustment) break;
      }
      return new Date(epoch);
    };
    const localTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    const updateLocalEquivalents = () => page.querySelectorAll('[data-local-equivalent-for]').forEach((helper) => {
      const input = document.getElementById(helper.dataset.localEquivalentFor);
      const converted = input?.value && parseSiteDateTime(input.value, page.dataset.siteTimezone || 'UTC');
      helper.textContent = converted ? `Your local time: ${localTime.format(converted)}` : 'Your local time: enter a time to convert.';
    });
    page.querySelectorAll('[data-local-equivalent-for]').forEach((helper) => {
      document.getElementById(helper.dataset.localEquivalentFor)?.addEventListener('input', updateLocalEquivalents);
    });
    updateLocalEquivalents();
    const updateDuration = () => {
      if (!duration || !scheduleStart?.value || !scheduleEnd?.value) {
        if (duration) duration.textContent = 'Choose a start and end to see the duration.';
        return;
      }
      const start = parseSiteDateTime(scheduleStart.value, page.dataset.siteTimezone || 'UTC');
      const end = parseSiteDateTime(scheduleEnd.value, page.dataset.siteTimezone || 'UTC');
      const minutes = Math.round((end - start) / 60000);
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

    const startDialog = page.querySelector('[data-start-dialog]');
    const startForm = page.querySelector('[data-start-form]');
    const startTitle = startForm?.querySelector('[name="title"]');
    const startMessage = startForm?.querySelector('[name="message"]');
    const startEnd = startForm?.querySelector('[name="end_at"]');
    const openStart = () => {
      if (!startDialog || startDialog.open) return;
      startDialog.showModal();
      startTitle?.focus();
    };
    page.querySelectorAll('[data-open-start]').forEach((button) => button.addEventListener('click', openStart));
    page.querySelector('[data-end-active]')?.addEventListener('click', () => {
      page.querySelector('.maintenance-status-card.is-active form[data-maintenance-confirm]')?.requestSubmit();
    });
    page.querySelectorAll('[data-start-cancel]').forEach((button) => button.addEventListener('click', () => startDialog?.close()));
    const startPreviewTitle = page.querySelector('[data-start-preview-title]');
    const startPreviewMessage = page.querySelector('[data-start-preview-message]');
    const updateStartPreview = () => {
      if (startPreviewTitle) startPreviewTitle.textContent = startTitle?.value.trim() || 'Maintenance in progress';
      if (startPreviewMessage) startPreviewMessage.textContent = startMessage?.value.trim() || 'We are performing maintenance. Please check back soon.';
    };
    startTitle?.addEventListener('input', updateStartPreview);
    startMessage?.addEventListener('input', updateStartPreview);
    updateStartPreview();
    const siteTimeOptions = { timeZone: page.dataset.siteTimezone || 'UTC' };
    const formatSiteInput = (date) => {
      const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
        ...siteTimeOptions, year: 'numeric', month: '2-digit', day: '2-digit',
        hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
      }).formatToParts(date).map((part) => [part.type, part.value]));
      return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
    };
    startForm?.querySelectorAll('[data-duration-minutes]').forEach((button) => button.addEventListener('click', () => {
      if (startEnd) startEnd.value = formatSiteInput(new Date(Date.now() + Number(button.dataset.durationMinutes) * 60000));
      updateLocalEquivalents();
    }));
    startForm?.querySelector('[data-duration-open]')?.addEventListener('click', () => {
      if (startEnd) startEnd.value = '';
      updateLocalEquivalents();
    });
    if (startDialog?.dataset.reopen === 'true') {
      startDialog.showModal();
      startTitle?.focus();
    }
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
