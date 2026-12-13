(() => {
  "use strict";

  const root = document.getElementById("clickwise-tour");
  const configNode = document.getElementById("clickwise-tour-config");
  if (!root || !configNode || !window.htmx) return;

  let config;
  try {
    config = JSON.parse(configNode.textContent);
  } catch {
    return;
  }

  const welcome = root.querySelector("[data-tour-welcome]");
  const bubble = root.querySelector("[data-tour-bubble]");
  const spotlight = root.querySelector("[data-tour-spotlight]");
  const shade = root.querySelector("[data-tour-shade]");
  const title = root.querySelector("[data-tour-title]");
  const copy = root.querySelector("[data-tour-copy]");
  const counter = root.querySelector("[data-tour-counter]");
  const actions = root.querySelector("[data-tour-actions]");
  const feedback = root.querySelector("[data-tour-feedback]");
  const welcomeFeedback = root.querySelector("[data-tour-welcome-feedback]");
  const statusRegion = root.querySelector("#tour-state");
  const form = document.createElement("form");
  const csrf = document.querySelector('[name="csrfmiddlewaretoken"]')?.value || "";
  let index = Number.isInteger(config.step) ? config.step : 0;
  let activeTarget = null;
  let previousFocus = null;
  let pending = null;
  let positionFrame = 0;
  let targetObserver = null;
  let recoveringTarget = false;
  const tourSheet = [...document.styleSheets].find((sheet) => sheet.href?.includes("/css/tour.css"));

  function setRuleStyle(selector, properties) {
    if (!tourSheet) return;
    let rules;
    try {
      rules = [...tourSheet.cssRules];
    } catch {
      return;
    }
    const rule = rules.find((candidate) => candidate.selectorText === selector);
    if (!rule) return;
    Object.entries(properties).forEach(([property, value]) => rule.style.setProperty(property, value));
  }

  form.hidden = true;
  form.method = "post";
  form.action = config.endpoint;
  form.setAttribute("hx-post", config.endpoint);
  form.setAttribute("hx-target", "#tour-state");
  form.setAttribute("hx-swap", "innerHTML");
  form.innerHTML = '<input type="hidden" name="csrfmiddlewaretoken"><input type="hidden" name="version"><input type="hidden" name="action"><input type="hidden" name="step"><input type="hidden" name="from_step">';
  form.elements.namedItem("csrfmiddlewaretoken").value = csrf;
  root.append(form);
  window.htmx.process(form);

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const pathname = () => `${window.location.pathname}`;
  const pageUrl = (step) => config.pageUrls[step?.page] || pathname();
  const stepCount = config.steps.length;

  function setShade(rect) {
    const width = window.innerWidth;
    const height = window.innerHeight;
    const paneSelectors = [".tour-pane-top", ".tour-pane-left", ".tour-pane-right", ".tour-pane-bottom"];
    const bounds = rect ? {
      top: Math.max(0, rect.top - 8),
      right: Math.min(width, rect.right + 8),
      bottom: Math.min(height, rect.bottom + 8),
      left: Math.max(0, rect.left - 8),
    } : { top: 0, right: 0, bottom: 0, left: 0 };
    const boxes = rect ? [
      [0, 0, width, bounds.top],
      [0, bounds.top, bounds.left, bounds.bottom - bounds.top],
      [bounds.right, bounds.top, width - bounds.right, bounds.bottom - bounds.top],
      [0, bounds.bottom, width, height - bounds.bottom],
    ] : [[0, 0, width, height], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]];
    boxes.forEach(([left, top, paneWidth, paneHeight], paneIndex) => {
      setRuleStyle(paneSelectors[paneIndex], {
        left: `${left}px`,
        top: `${top}px`,
        width: `${Math.max(0, paneWidth)}px`,
        height: `${Math.max(0, paneHeight)}px`,
      });
    });
  }

  function updatePosition() {
    if (root.hidden) return;
    if (welcome.hidden && !bubble.hidden && activeTarget?.isConnected) {
      const rect = activeTarget.getBoundingClientRect();
      if (!rect.width || !rect.height) {
        recoverTarget();
        return;
      }
      setShade(rect);
      spotlight.hidden = false;
      setRuleStyle(".tour-spotlight", {
        left: `${rect.left - 5}px`,
        top: `${rect.top - 5}px`,
        width: `${rect.width + 10}px`,
        height: `${rect.height + 10}px`,
      });
      placeBubble(rect);
    } else if (activeTarget && !activeTarget.isConnected && bubble.hidden === false) {
      if (index < stepCount - 1) actionFor("tour-next");
      else actionFor("tour-complete");
    } else if (!welcome.hidden) {
      setShade(null);
      spotlight.hidden = true;
    } else {
      setShade(null);
      spotlight.hidden = true;
      placeBubble(null);
    }
  }

  function recoverTarget() {
    if (recoveringTarget) return;
    const stepIndex = index;
    const step = config.steps[stepIndex];
    if (!step?.target) return;
    recoveringTarget = true;
    findTarget(step).then((target) => {
      recoveringTarget = false;
      if (root.hidden || index !== stepIndex) return;
      if (target) {
        activeTarget = target;
        schedulePosition();
      } else if (index < stepCount - 1) {
        actionFor("tour-next");
      }
    });
  }

  function schedulePosition() {
    if (positionFrame) cancelAnimationFrame(positionFrame);
    positionFrame = requestAnimationFrame(() => {
      positionFrame = 0;
      updatePosition();
    });
  }

  function placeBubble(rect) {
    if (bubble.hidden) return;
    const margin = 10;
    const width = Math.min(470, window.innerWidth - 28);
    if (rect && window.innerWidth > 640) {
      const bubbleHeight = bubble.offsetHeight;
      const gap = 16;
      const rightSpace = window.innerWidth - rect.right - gap - margin;
      const leftSpace = rect.left - gap - margin;
      let left;
      if (rightSpace >= width) left = rect.right + gap;
      else if (leftSpace >= width) left = rect.left - width - gap;
      else left = Math.max(margin, Math.min(window.innerWidth - width - margin, rect.left));
      let top = rect.top + rect.height / 2 - bubbleHeight / 2;
      top = Math.max(margin, Math.min(window.innerHeight - bubbleHeight - margin, top));
      setRuleStyle(".tour-bubble", { left: `${left}px`, top: `${top}px` });
      return;
    }
    if (rect) {
      const bubbleHeight = bubble.offsetHeight;
      const below = window.innerHeight - rect.bottom - 12;
      const above = rect.top - 12;
      const top = below >= Math.min(bubbleHeight, 210)
        ? rect.bottom + 12
        : above >= Math.min(bubbleHeight, 210)
          ? rect.top - bubbleHeight - 12
          : Math.max(8, Math.min(window.innerHeight - bubbleHeight - 8, rect.bottom + 12));
      setRuleStyle(".tour-bubble", { left: `${Math.max(margin, (window.innerWidth - width) / 2)}px`, top: `${top}px` });
    } else {
      setRuleStyle(".tour-bubble", {
        left: `${Math.max(margin, (window.innerWidth - width) / 2)}px`,
        top: `${Math.max(margin, window.innerHeight - bubble.offsetHeight - margin)}px`,
      });
    }
  }

  function makeButton(label, action, variant = "secondary") {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `tour-button tour-button-${variant}`;
    button.textContent = label;
    button.dataset.action = action;
    button.setAttribute(`data-${action}`, "");
    button.addEventListener("click", () => actionFor(button.dataset.action));
    return button;
  }

  function renderStep(stepIndex, shouldFocus = true) {
    index = stepIndex;
    const step = config.steps[index];
    if (!step) return closeTour(false);
    const expectedPath = pageUrl(step);
    if (stepIndex > 0 && pathname() !== expectedPath) {
      window.location.assign(expectedPath);
      return;
    }

    welcome.hidden = true;
    bubble.hidden = false;
    spotlight.hidden = true;
    root.hidden = false;
    title.textContent = step.title || "Clickwise";
    copy.textContent = step.text || "";
    counter.textContent = `${index + 1} of ${stepCount}`;
    actions.replaceChildren();

    if (index > 0) actions.append(makeButton("Back", "tour-back"));
    actions.append(makeButton("Skip", "tour-skip"));
    if (step.kind === "finish") {
      actions.append(makeButton(step.cta || "Finish", "tour-cta", "primary"));
    } else {
      actions.append(makeButton("Next", "tour-next", "primary"));
    }

    findTarget(step).then((target) => {
      if (index !== stepIndex || root.hidden) return;
      activeTarget = target;
      if (step.target && !target) {
        if (index < stepCount - 1) actionFor("tour-next");
        else actionFor("tour-complete");
        return;
      }
      if (target) {
        target.scrollIntoView({ behavior: prefersReducedMotion.matches ? "auto" : "smooth", block: "center", inline: "nearest" });
        if (targetObserver) targetObserver.disconnect();
        if ("ResizeObserver" in window) {
          targetObserver = new ResizeObserver(schedulePosition);
          targetObserver.observe(target);
        }
      }
      schedulePosition();
      if (shouldFocus) bubble.focus({ preventScroll: true });
    });
  }

  async function findTarget(step) {
    if (!step.target) return null;
    let target = document.querySelector(`[data-tour="${CSS.escape(step.target)}"]`);
    if (target && target.getClientRects().length) return target;
    if (target?.closest("[data-nav-drawer]")) {
      const toggle = document.querySelector("[data-nav-toggle]");
      if (toggle?.getAttribute("aria-expanded") !== "true") toggle?.click();
    } else if (target?.closest(".app-sidebar")) {
      const toggle = document.querySelector("[data-open-sidebar]");
      if (toggle?.getAttribute("aria-expanded") !== "true") toggle?.click();
    }
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    target = document.querySelector(`[data-tour="${CSS.escape(step.target)}"]`);
    return target?.getClientRects().length ? target : null;
  }

  function showWelcome() {
    const firstName = config.firstName || "there";
    const welcomeTitle = root.querySelector("#tour-welcome-title");
    const welcomeCopy = root.querySelector("[data-tour-welcome-copy]");
    const welcomeStep = config.steps.find((step) => step.kind === "welcome");
    welcomeTitle.textContent = `Welcome, ${firstName}!`;
    welcomeCopy.textContent = welcomeStep?.text || "Clickwise helps you practise safer everyday habits.";
    root.hidden = false;
    welcome.hidden = false;
    bubble.hidden = true;
    document.body.classList.add("tour-modal-open");
    [...document.body.children].forEach((child) => {
      if (child !== root && !["SCRIPT", "LINK"].includes(child.tagName)) child.inert = true;
    });
    setShade(null);
    welcome.querySelector("[data-tour-start]").focus({ preventScroll: true });
  }

  function closeTour(restoreFocus = true) {
    root.hidden = true;
    document.body.classList.remove("tour-modal-open");
    [...document.body.children].forEach((child) => { child.inert = false; });
    activeTarget = null;
    if (targetObserver) targetObserver.disconnect();
    if (restoreFocus && previousFocus?.isConnected) previousFocus.focus({ preventScroll: true });
  }

  function announceError(statusCode) {
    const visibleFeedback = welcome.hidden ? feedback : welcomeFeedback;
    visibleFeedback.hidden = false;
    visibleFeedback.dataset.kind = "error";
    visibleFeedback.textContent = statusCode === 409
      ? "Your tour changed in another tab. Refresh to pick up where you left off."
      : statusCode === 429
        ? "Please wait a moment, then try again."
        : "Your place could not be saved. Check your connection and try again.";
    statusRegion.textContent = visibleFeedback.textContent;
  }

  function send(action, step = index, meta = {}) {
    if (pending) return;
    pending = { action, step, ...meta };
    root.querySelectorAll("[data-tour-actions] button, [data-tour-start], [data-tour-skip], [data-tour-dismiss]").forEach((button) => { button.disabled = true; });
    form.elements.namedItem("version").value = config.version;
    form.elements.namedItem("action").value = action;
    form.elements.namedItem("step").value = String(step);
    form.elements.namedItem("from_step").value = String(index);
    form.setAttribute("hx-request", '{"timeout":15000}');
    bubble.setAttribute("aria-busy", "true");
    welcome.setAttribute("aria-busy", "true");
    const visibleFeedback = welcome.hidden ? feedback : welcomeFeedback;
    visibleFeedback.hidden = false;
    visibleFeedback.dataset.kind = "loading";
    visibleFeedback.textContent = "Saving your place…";
    window.htmx.trigger(form, "submit");
  }

  function actionFor(action) {
    if (action === "tour-start") return send("start", 1, { nextIndex: 1 });
    if (action === "tour-skip") return send("skip");
    if (action === "tour-dismiss") return send("dismiss");
    if (action === "tour-back") return send("progress", index - 1, { nextIndex: index - 1 });
    if (action === "tour-next") return send("progress", index + 1, { nextIndex: index + 1 });
    if (action === "tour-cta") return send("complete", index, { destination: config.steps[index]?.cta_url });
    if (action === "tour-complete") return send("complete", index, { destination: config.pageUrls[config.steps[index]?.page] });
  }

  document.addEventListener("htmx:afterRequest", (event) => {
    if (event.detail.elt !== form || !pending) return;
    const request = pending;
    pending = null;
    const xhr = event.detail.xhr;
    root.querySelectorAll("[data-tour-actions] button, [data-tour-start], [data-tour-skip], [data-tour-dismiss]").forEach((button) => { button.disabled = false; });
    bubble.removeAttribute("aria-busy");
    welcome.removeAttribute("aria-busy");
    if (!xhr || xhr.status < 200 || xhr.status >= 300) {
      announceError(xhr?.status);
      return;
    }
    feedback.hidden = true;
    welcomeFeedback.hidden = true;
    feedback.textContent = "";
    welcomeFeedback.textContent = "";
    statusRegion.textContent = "";
    if (request.action === "skip" || request.action === "dismiss") {
      closeTour(true);
      return;
    }
    if (request.action === "complete") {
      closeTour(false);
      if (request.destination) window.location.assign(request.destination);
      return;
    }
    const nextIndex = request.nextIndex;
    const nextStep = config.steps[nextIndex];
    if (nextStep && pathname() !== pageUrl(nextStep)) {
      window.location.assign(pageUrl(nextStep));
      return;
    }
    renderStep(nextIndex);
  });

  document.addEventListener("htmx:afterSwap", () => {
    if (activeTarget && !activeTarget.isConnected && !pending) {
      if (index < stepCount - 1) actionFor("tour-next");
      else actionFor("tour-complete");
    }
  });

  root.querySelector("[data-tour-start]").addEventListener("click", () => send("start", 1, { nextIndex: 1 }));
  root.querySelector("[data-tour-skip]").addEventListener("click", () => send("skip"));
  root.querySelector("[data-tour-dismiss]").addEventListener("click", () => send("dismiss"));

  welcome.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      send("skip");
    } else if (event.key === "Tab") {
      const focusable = [...welcome.querySelectorAll("button:not(:disabled)")];
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && (document.activeElement === first || document.activeElement === welcome)) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && (document.activeElement === last || document.activeElement === welcome)) { event.preventDefault(); first.focus(); }
    }
  });

  document.addEventListener("keydown", (event) => {
    if (root.hidden || !welcome.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      send("skip");
    } else if (event.key === "ArrowRight" || event.key === "Enter") {
      if (event.target instanceof HTMLButtonElement || event.target instanceof HTMLAnchorElement) return;
      event.preventDefault();
      actionFor(index === stepCount - 1 ? "tour-cta" : "tour-next");
    } else if (event.key === "ArrowLeft" && index > 0) {
      event.preventDefault();
      actionFor("tour-back");
    }
  });

  document.addEventListener("scroll", schedulePosition, { passive: true, capture: true });
  window.addEventListener("resize", schedulePosition, { passive: true });
  window.visualViewport?.addEventListener("resize", schedulePosition, { passive: true });

  const replayForm = document.querySelector("[data-tour-replay-form]");
  replayForm?.addEventListener("submit", () => {
    const submit = replayForm.querySelector("button[type=submit]");
    if (submit) submit.disabled = true;
  });

  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  if (config.status === "not_started" || index === 0) {
    showWelcome();
  } else {
    const currentStep = config.steps[index];
    if (currentStep && pathname() !== pageUrl(currentStep)) {
      window.location.replace(pageUrl(currentStep));
    } else {
      renderStep(index, false);
    }
  }
})();
