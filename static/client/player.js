htmx.config.allowEval = false;
htmx.config.allowScriptTags = false;
htmx.config.includeIndicatorStyles = false;

(() => {
  function revealDestination(control) {
    const card = control.closest('.email-card');
    const bar = card?.querySelector('[data-url-reveal]');
    const output = bar?.querySelector('[data-url-output]');
    const destination = control.dataset.realUrl;

    if (!bar || !output || !destination) return;
    output.textContent = destination;
    bar.hidden = false;
  }

  document.addEventListener('click', (event) => {
    const control = event.target.closest('.simulated-link');
    if (control) revealDestination(control);
  });

  document.addEventListener('keydown', (event) => {
    const control = event.target.closest('.simulated-link');
    if (control && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      revealDestination(control);
    }
  });

  document.addEventListener('htmx:afterSwap', (event) => {
    if (event.detail.target?.id !== 'player-screen') return;

    const screen = event.detail.target.querySelector('[data-screen-view]')?.dataset.screenView;
    document.querySelectorAll('.player-nav [data-screen]').forEach((button) => {
      const isCurrent = button.dataset.screen === screen;
      button.classList.toggle('is-current', isCurrent);
      if (isCurrent) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
  });
})();
