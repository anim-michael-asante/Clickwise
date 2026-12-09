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

  const init = () => { wireEmailLinks(); wireHints(); };
  document.addEventListener('DOMContentLoaded', init);
  document.addEventListener('htmx:afterSwap', init);
})();
