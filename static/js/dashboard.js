document.querySelectorAll("[data-stat-card]").forEach((card) => {
  if (Number(card.dataset.statValue) === 0) {
    card.dataset.zero = "true";
    const number = card.querySelector("[data-stat-number]");
    if (number) {
      number.dataset.zeroLabel = card.dataset.zeroLabel || "No activity yet";
    }
  }
  card.removeAttribute("aria-busy");
});

document.querySelectorAll("[data-confirm-submit]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirmSubmit)) {
      event.preventDefault();
    }
  });
});

document.querySelectorAll("form").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (event.defaultPrevented) {
      return;
    }
    const button = event.submitter;
    if (!button || !button.hasAttribute("data-loading-text")) {
      return;
    }
    button.disabled = true;
    button.textContent = button.dataset.loadingText;
  });
});
