document.querySelectorAll("[data-stat-card]").forEach((card) => {
  if (Number(card.dataset.statValue) === 0) {
    card.dataset.zero = "true";
  }
  card.removeAttribute("aria-busy");
});
