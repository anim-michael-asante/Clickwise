(() => {
  const navToggle = document.querySelector('[data-nav-toggle]');
  const navDrawer = document.querySelector('[data-nav-drawer]');
  const notificationTrigger = document.querySelector('[data-notification-trigger]');
  const notificationPopover = document.querySelector('[data-notification-popover]');
  const searchTrigger = document.querySelector('[data-search-trigger]');

  function closeNav(returnFocus = false) {
    if (!navToggle || !navDrawer) return;
    navToggle.setAttribute('aria-expanded', 'false');
    navDrawer.classList.remove('is-open');
    if (returnFocus) navToggle.focus();
  }

  navToggle?.addEventListener('click', () => {
    const open = navToggle.getAttribute('aria-expanded') !== 'true';
    navToggle.setAttribute('aria-expanded', String(open));
    navDrawer?.classList.toggle('is-open', open);
    if (open) navDrawer?.querySelector('a')?.focus();
  });

  navDrawer?.addEventListener('click', (event) => {
    if (event.target.closest('a')) closeNav();
  });

  const learnTabs = document.querySelector('[data-learn-tabs]');
  learnTabs?.addEventListener('keydown', (event) => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    const tabs = [...learnTabs.querySelectorAll('[role="tab"]')];
    const current = tabs.indexOf(document.activeElement);
    if (current < 0) return;
    event.preventDefault();
    const next = event.key === 'Home' ? 0
      : event.key === 'End' ? tabs.length - 1
        : (current + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length;
    tabs.forEach((tab, index) => { tab.tabIndex = index === next ? 0 : -1; });
    tabs[next].focus();
  });

  notificationTrigger?.addEventListener('click', () => {
    const open = notificationTrigger.getAttribute('aria-expanded') !== 'true';
    notificationTrigger.setAttribute('aria-expanded', String(open));
    if (notificationPopover) notificationPopover.hidden = !open;
  });

  document.addEventListener('click', (event) => {
    if (notificationPopover?.hidden === false
      && !event.target.closest('.notification-wrap')) {
      notificationPopover.hidden = true;
      notificationTrigger?.setAttribute('aria-expanded', 'false');
    }
    if (navDrawer?.classList.contains('is-open')
      && !event.target.closest('.participant-navigation')
      && !event.target.closest('[data-nav-toggle]')) closeNav();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    closeNav(true);
    if (notificationPopover?.hidden === false) {
      notificationPopover.hidden = true;
      notificationTrigger?.setAttribute('aria-expanded', 'false');
      notificationTrigger?.focus();
    }
  });

  searchTrigger?.addEventListener('click', () => {
    const search = document.querySelector('[data-path-search]');
    if (!search) {
      const learnLink = document.querySelector('.participant-navigation a[href*="/learn/"]');
      window.location.assign(`${learnLink?.href || '/learn/'}?focus-search=1`);
      return;
    }
    search.scrollIntoView({ behavior: 'smooth', block: 'center' });
    search.focus({ preventScroll: true });
  });

  const grid = document.querySelector('[data-path-grid]');
  if (!grid) return;

  const searchInput = document.querySelector('[data-path-search]');
  const difficultyFilter = document.querySelector('[data-difficulty-filter]');
  const countOutput = document.querySelector('[data-results-count]');
  const noResults = document.querySelector('[data-no-results]');
  const clearButtons = [...document.querySelectorAll('[data-clear-filters], [data-clear-filters-empty]')];
  const cards = [...grid.querySelectorAll('[data-path-card]')];

  function applyFilters() {
    const query = (searchInput?.value || '').trim().toLocaleLowerCase();
    const difficulty = difficultyFilter?.value || 'all';
    let visibleCount = 0;

    for (const card of cards) {
      const haystack = (card.dataset.search || '').toLocaleLowerCase();
      const matches = (!query || haystack.includes(query))
        && (difficulty === 'all' || card.dataset.difficulty === difficulty);
      card.hidden = !matches;
      if (matches) visibleCount += 1;
    }

    if (countOutput) countOutput.textContent = `Showing ${visibleCount} of ${cards.length} paths`;
    if (noResults) noResults.hidden = visibleCount !== 0;
    const hasFilters = Boolean(query) || difficulty !== 'all';
    document.querySelector('.path-controls')?.classList.toggle('has-active-filters', hasFilters);
    clearButtons.forEach((button) => {
      button.hidden = button.hasAttribute('data-clear-filters') && !hasFilters;
      button.disabled = !hasFilters;
    });
  }

  searchInput?.addEventListener('input', applyFilters);
  difficultyFilter?.addEventListener('change', applyFilters);
  function clearFilters() {
    if (searchInput) searchInput.value = '';
    if (difficultyFilter) difficultyFilter.value = 'all';
    applyFilters();
    searchInput?.focus();
  }
  clearButtons.forEach((button) => button.addEventListener('click', clearFilters));
  const backToTop = document.querySelector('[data-back-to-top]');
  const footer = document.querySelector('.participant-footer');
  const updateBackToTop = () => {
    if (!backToTop) return;
    const footerVisible = footer && footer.getBoundingClientRect().top < window.innerHeight;
    backToTop.hidden = window.scrollY <= 400 || Boolean(footerVisible);
  };
  window.addEventListener('scroll', updateBackToTop, { passive: true });
  window.addEventListener('resize', updateBackToTop);
  updateBackToTop();
  backToTop?.addEventListener('click', () => {
    const behavior = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
    window.scrollTo({ top: 0, behavior });
  });

  if (new URLSearchParams(window.location.search).get('focus-search') === '1') {
    window.requestAnimationFrame(() => searchInput?.focus());
  }
  applyFilters();
})();
