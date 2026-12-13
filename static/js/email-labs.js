(() => {
  const parseLinks = () => {
    const node = document.getElementById('lab-links');
    if (!node) return [];
    try { return JSON.parse(node.textContent); } catch { return []; }
  };

  const wireEmailLinks = () => {
    const frame = document.querySelector('.inbox-body');
    const output = document.querySelector('[data-link-reveal]');
    if (!frame || !output) return;
    frame.addEventListener('load', () => {
      let doc;
      try { doc = frame.contentDocument; } catch { return; }
      const links = parseLinks();
      doc.querySelectorAll('span').forEach((span) => {
        const match = links.find((link) => span.textContent.trim() === link.display_text.trim());
        if (!match) return;
        span.tabIndex = 0;
        span.setAttribute('role', 'button');
        span.dataset.realUrl = match.real_url;
        span.classList.add('lab-inert-link');
        const reveal = () => { output.textContent = `Destination (will not open): ${span.dataset.realUrl}`; };
        span.addEventListener('click', reveal);
        span.addEventListener('focus', reveal);
        span.addEventListener('keydown', (event) => {
          if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); reveal(); }
        });
      });
    }, { once: true });
  };

  const wireHints = () => {
    const button = document.querySelector('[data-hint-url]');
    if (!button || button.dataset.wired) return;
    button.dataset.wired = 'true';
    button.addEventListener('click', async () => {
      const form = button.closest('form');
      const csrf = form?.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
      button.disabled = true;
      try {
        const response = await fetch(button.dataset.hintUrl, {
          method: 'POST', credentials: 'same-origin',
          headers: {'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest'},
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || 'Could not load a hint.');
        const message = document.querySelector('[data-hint-message]');
        if (message) message.textContent = payload.hint;
        const left = document.querySelector('[data-hints-left]');
        if (left) left.textContent = `${3 - payload.remaining} of 3 used`;
        button.disabled = payload.remaining === 0;
      } catch (error) {
        const message = document.querySelector('[data-hint-message]');
        if (message) message.textContent = error.message;
        button.disabled = false;
      }
    });
  };

  const animateResult = () => {
    // Feedback and Doherty Threshold: start reward and nav updates as soon as HTMX swaps the result.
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

  const init = () => { wireEmailLinks(); wireHints(); wireCueDisclosure(); animateResult(); };
  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('htmx:afterSwap', init);
  document.addEventListener('htmx:oobAfterSwap', init);
})();
