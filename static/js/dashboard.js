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

document.querySelectorAll("form").forEach((form) => {
  form.addEventListener("submit", (event) => {
    const confirmation = event.submitter?.dataset.confirmSubmit || form.dataset.confirmSubmit;
    if (confirmation && !window.confirm(confirmation)) {
      event.preventDefault();
    }
  });
});

document.querySelectorAll(".participant-icon-button").forEach((button) => {
  button.form?.addEventListener("submit", (event) => {
    if (event.defaultPrevented || event.submitter !== button) {
      return;
    }
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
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
    if (button.classList.contains("participant-icon-button")) {
      button.setAttribute("aria-label", button.dataset.loadingText);
      button.title = button.dataset.loadingText;
    } else {
      button.textContent = button.dataset.loadingText;
    }
  });
});
