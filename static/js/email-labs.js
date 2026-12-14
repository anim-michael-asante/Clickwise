(() => {
  const parseLinks = () => {
    const node = document.getElementById('lab-links');
    if (!node) return [];
    try { return JSON.parse(node.textContent); } catch { return []; }
  };

  // Visibility of system status: show a destination immediately, without allowing the simulated link to navigate.
  const wireEmailLinks = () => {
    const frame = document.querySelector('.inbox-body');
    const output = document.querySelector('[data-link-reveal]');
    const outputText = output?.querySelector('[data-link-reveal-text]');
    if (!frame || !output || frame.dataset.wired) return;
    frame.dataset.wired = 'true';
    frame.addEventListener('load', () => {
      let doc;
      try { doc = frame.contentDocument; } catch { return; }
      if (!doc?.body) return;
      frame.style.height = `${Math.max(180, doc.body.scrollHeight + 8)}px`;
      const links = parseLinks();
      doc.querySelectorAll('a, span').forEach((node) => {
        const match = links.find((link) => node.textContent.trim() === link.display_text.trim());
        if (!match) return;
        node.tabIndex = 0;
        node.setAttribute('role', 'button');
        node.setAttribute('aria-label', `Inspect destination for ${match.display_text}`);
        node.dataset.realUrl = match.real_url;
        node.classList.add('lab-inert-link');
        const reveal = (event) => {
          event?.preventDefault();
          if (outputText) outputText.textContent = `Destination: ${node.dataset.realUrl} · Links cannot open here.`;
        };
        node.addEventListener('click', reveal);
        node.addEventListener('mouseenter', reveal);
        node.addEventListener('focus', reveal);
        node.addEventListener('keydown', (event) => {
          if (event.key === 'Enter' || event.key === ' ') reveal(event);
        });
      });
    }, {once: true});
  };

  // Hick's Law and progressive disclosure: a chip reveals one area while checkbox state survives category changes.
  const wireSignPicker = () => {
    const form = document.querySelector('[data-lab-answer]');
    if (!form || form.dataset.pickerWired) return;
    form.dataset.pickerWired = 'true';
    const chips = [...form.querySelectorAll('[data-sign-filter]')];
    const rows = [...form.querySelectorAll('[data-sign-row]')];
    const prompt = form.querySelector('[data-sign-prompt]');
    const emptyMessage = form.querySelector('[data-sign-empty]');
    const checkButton = form.querySelector('[data-check-answer]');
    const summary = form.querySelector('[data-selection-summary]');

    const update = () => {
      const selectedArea = chips.find((chip) => chip.getAttribute('aria-pressed') === 'true')?.dataset.signFilter;
      rows.forEach((row) => { row.hidden = !selectedArea || row.dataset.element !== selectedArea; });
      if (prompt) prompt.hidden = Boolean(selectedArea);
      if (emptyMessage) emptyMessage.hidden = !selectedArea || rows.some((row) => row.dataset.element === selectedArea);
      chips.forEach((chip) => {
        const area = chip.dataset.signFilter;
        const count = form.querySelectorAll(`[data-sign-row][data-element="${area}"] input:checked`).length;
        const badge = chip.querySelector('[data-sign-count]');
        if (badge) {
          badge.textContent = String(count);
          badge.setAttribute('aria-label', `${count} selected`);
        }
      });
      const chosenVerdict = form.querySelector('[data-verdict-choice]:checked');
      const selectedSigns = form.querySelectorAll('[data-sign-choice]:checked').length;
      const verdictLabel = chosenVerdict
        ? (chosenVerdict.value === 'phishing' ? 'Phishing' : 'Clean')
        : null;
      if (summary) {
        summary.textContent = verdictLabel
          ? `${verdictLabel} · ${selectedSigns} ${selectedSigns === 1 ? 'sign' : 'signs'} selected`
          : 'Choose a verdict to continue.';
      }
      if (checkButton) checkButton.disabled = !chosenVerdict || form.dataset.submitting === 'true';
    };

    chips.forEach((chip) => chip.addEventListener('click', () => {
      const wasPressed = chip.getAttribute('aria-pressed') === 'true';
      chips.forEach((item) => item.setAttribute('aria-pressed', 'false'));
      if (!wasPressed) chip.setAttribute('aria-pressed', 'true');
      update();
    }));
    form.addEventListener('change', update);
    form.addEventListener('submit', () => {
      form.dataset.submitting = 'true';
      form.setAttribute('aria-busy', 'true');
      if (checkButton) {
        checkButton.disabled = true;
        checkButton.textContent = 'Checking your answer…';
      }
    });
    form.addEventListener('htmx:responseError', () => {
      form.dataset.submitting = 'false';
      form.removeAttribute('aria-busy');
      if (checkButton) checkButton.textContent = 'Check my answer';
      update();
    });
    update();
  };

  const wireHints = () => {
    const button = document.querySelector('[data-hint-url]');
    if (!button || button.dataset.wired) return;
    button.dataset.wired = 'true';
    button.addEventListener('click', async () => {
      const form = button.closest('form');
      const csrf = form?.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
      const message = form?.querySelector('[data-hint-message]');
      button.disabled = true;
      if (message) message.textContent = 'Loading hint…';
      try {
        const response = await fetch(button.dataset.hintUrl, {
          method: 'POST', credentials: 'same-origin',
          headers: {'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest'},
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || 'Could not load a hint.');
        if (message) message.textContent = payload.hint;
        const left = form?.querySelector('[data-hints-left]');
        if (left) left.textContent = `${3 - payload.remaining} of 3 used`;
        button.disabled = payload.remaining === 0;
      } catch (error) {
        if (message) message.textContent = error.message;
        button.disabled = false;
      }
    });
  };

  const animateResult = () => {
    // Doherty Threshold: update reward counters as soon as HTMX displays the result.
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    document.querySelectorAll('[data-points-count]').forEach((node) => {
      if (node.dataset.animated) return;
      node.dataset.animated = 'true';
      const end = Number(node.textContent.trim()) || 0;
      if (reduced) return;
      const startAt = performance.now();
      const tick = (now) => {
        const ratio = Math.min(1, (now - startAt) / 350);
        node.textContent = String(Math.round(end * ratio));
        if (ratio < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    });
    document.querySelectorAll('[data-count-from]').forEach((node) => {
      if (node.dataset.countFrom === '' || reduced) return;
      const from = Number(node.dataset.countFrom);
      const to = Number(node.textContent.trim());
      if (!Number.isFinite(from) || !Number.isFinite(to)) return;
      const chip = node.closest('.points-chip, .streak-chip');
      if (chip?.classList.contains('points-chip')) chip.setAttribute('aria-label', `${to} points`);
      if (chip?.classList.contains('streak-chip')) chip.setAttribute('aria-label', `${to} day streak`);
      chip?.classList.add('is-pulsing');
      if (from === to) return;
      const startAt = performance.now();
      const tick = (now) => {
        const ratio = Math.min(1, (now - startAt) / 350);
        node.textContent = String(Math.round(from + (to - from) * ratio));
        if (ratio < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
      node.removeAttribute('data-count-from');
    });
  };

  const wireCueDisclosure = () => {
    document.querySelectorAll('[data-show-cues]').forEach((button) => {
      if (button.dataset.wired) return;
      button.dataset.wired = 'true';
      button.addEventListener('click', () => {
        const expanded = button.getAttribute('aria-expanded') === 'true';
        document.querySelectorAll('.cue-card-extra').forEach((card) => { card.hidden = expanded; });
        button.setAttribute('aria-expanded', String(!expanded));
        button.textContent = expanded ? `Show ${document.querySelectorAll('.cue-card-extra').length} more cues` : 'Show fewer cues';
      });
    });
  };

  const init = () => { wireEmailLinks(); wireSignPicker(); wireHints(); wireCueDisclosure(); animateResult(); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init, {once: true});
  else init();
  document.addEventListener('htmx:afterSwap', init);
  document.addEventListener('htmx:oobAfterSwap', init);
})();
