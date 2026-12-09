const authForms = document.querySelectorAll("[data-auth-form]");

function showFieldError(input, message) {
  const field = input.closest(".form-field");
  const error = document.getElementById(`${input.id}-error`);
  field.classList.toggle("is-invalid", Boolean(message));
  input.setAttribute("aria-invalid", message ? "true" : "false");
  error.textContent = message || "";
}

function validationMessage(input) {
  if (input.validity.valueMissing || (input.dataset.trim === "true" && !input.value.trim())) {
    return "This field is required.";
  }
  if (input.validity.typeMismatch) {
    return "Enter a valid email address.";
  }
  if (input.validity.patternMismatch) {
    return "Use 3–30 letters, numbers, periods, underscores, or hyphens; start with a letter or number.";
  }
  if (input.validity.tooShort) {
    return `Use at least ${input.minLength} characters.`;
  }
  if (input.validity.tooLong) {
    return `Use ${input.maxLength} characters or fewer.`;
  }
  if (
    input.name === "password2" &&
    input.value !== document.querySelector("[name='password1']").value
  ) {
    return "Passwords do not match.";
  }
  return "";
}

function findFirstInvalidField(fields) {
  let firstInvalidField;
  for (const field of fields) {
    const error = validationMessage(field);
    showFieldError(field, error);
    if (error && !firstInvalidField) {
      firstInvalidField = field;
    }
  }
  return firstInvalidField;
}

for (const form of document.querySelectorAll("[data-signup-wizard]")) {
  const steps = [...form.querySelectorAll("[data-signup-step]")];
  const progress = form.querySelector("[data-signup-progress]");
  const actions = form.querySelector("[data-signup-actions]");
  const backButton = form.querySelector("[data-signup-back]");
  const nextButton = form.querySelector("[data-signup-next]");
  const createButton = form.querySelector(".signup-create-button");
  const stepCount = form.querySelector("[data-signup-step-count]");
  const message = form.querySelector("[data-form-message]");
  const stepNames = ["Your name", "Account details", "Password", "Review"];
  let activeStep = 0;

  function updateReview() {
    const firstName = form.querySelector("[name='first_name']").value.trim();
    const middleName = form.querySelector("[name='middle_name']").value.trim();
    const lastName = form.querySelector("[name='last_name']").value.trim();
    form.querySelector("[data-review-name]").textContent = [firstName, middleName, lastName]
      .filter(Boolean)
      .join(" ") || "—";
    form.querySelector("[data-review-username]").textContent = form.querySelector("[name='username']").value.trim() || "—";
    form.querySelector("[data-review-email]").textContent = form.querySelector("[name='email']").value.trim() || "—";
  }

  function activateStep(index, focusHeading = false) {
    activeStep = Math.max(0, Math.min(index, steps.length - 1));
    form._activeSignupStep = activeStep;
    steps.forEach((step, stepIndex) => {
      step.hidden = stepIndex !== activeStep;
      step.setAttribute("aria-hidden", String(stepIndex !== activeStep));
    });
    form.querySelectorAll("[data-progress-item]").forEach((item, itemIndex) => {
      item.classList.toggle("is-complete", itemIndex < activeStep);
      item.classList.toggle("is-current", itemIndex === activeStep);
      if (itemIndex === activeStep) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    form.querySelector(".signup-progress").style.setProperty("--signup-progress", `${activeStep / (steps.length - 1) * 75}%`);
    stepCount.textContent = `Step ${activeStep + 1} of ${steps.length} - ${stepNames[activeStep]}`;
    backButton.disabled = activeStep === 0;
    nextButton.hidden = activeStep === steps.length - 1;
    createButton.hidden = activeStep !== steps.length - 1;
    if (activeStep === steps.length - 1) updateReview();
    if (focusHeading) steps[activeStep].querySelector("h2").focus();
  }

  form._activateSignupStep = activateStep;
  form._signupSteps = steps;
  progress.hidden = false;
  actions.hidden = false;
  steps.forEach((step) => {
    step.querySelector("h2").tabIndex = -1;
  });

  const serverErrorStep = steps.findIndex((step) => step.querySelector(".form-field.is-invalid"));
  const startStep = serverErrorStep >= 0 ? serverErrorStep : (message.dataset.kind === "error" ? steps.length - 1 : 0);
  activateStep(startStep);

  nextButton.addEventListener("click", () => {
    const stepFields = [...steps[activeStep].querySelectorAll("input[required]")];
    const invalidField = findFirstInvalidField(stepFields);
    if (invalidField) {
      message.dataset.kind = "error";
      message.textContent = "Please correct the highlighted fields to continue.";
      message.hidden = false;
      invalidField.focus();
      return;
    }
    message.hidden = true;
    activateStep(activeStep + 1, true);
  });

  backButton.addEventListener("click", () => {
    if (activeStep > 0) activateStep(activeStep - 1, true);
  });
}

for (const form of authForms) {
  const fields = [...form.querySelectorAll("input[required]")];
  const message = form.querySelector("[data-form-message]");
  const submitButton = form.querySelector(".submit-button");

  for (const field of fields) {
    field.addEventListener("blur", () => {
      field.dataset.touched = "true";
      showFieldError(field, validationMessage(field));
    });
    field.addEventListener("input", () => {
      if (field.dataset.touched === "true" || field.getAttribute("aria-invalid") === "true") {
        showFieldError(field, validationMessage(field));
      }
      if (field.name === "password1") {
        const confirmation = form.querySelector("[name='password2']");
        if (confirmation && (confirmation.dataset.touched === "true" || confirmation.getAttribute("aria-invalid") === "true")) {
          showFieldError(confirmation, validationMessage(confirmation));
        }
      }
      if (
        message.dataset.kind === "error" &&
        (form._signupSteps
          ? [...form._signupSteps[form._activeSignupStep].querySelectorAll("input[required]")]
          : fields).every((requiredField) => !validationMessage(requiredField))
      ) {
        message.hidden = true;
      }
    });
  }

  form.addEventListener("submit", (event) => {
    const firstInvalidField = findFirstInvalidField(fields);
    if (firstInvalidField) {
      event.preventDefault();
      if (form._activateSignupStep) {
        const invalidStep = form._signupSteps.findIndex((step) => step.contains(firstInvalidField));
        if (invalidStep >= 0) form._activateSignupStep(invalidStep);
      }
      message.dataset.kind = "error";
      message.textContent = "Please correct the highlighted fields.";
      message.hidden = false;
      firstInvalidField.focus();
      return;
    }

    message.hidden = true;
    submitButton.disabled = true;
    const formKind = form.dataset.authForm;
    submitButton.textContent = formKind === "signup"
      ? "Creating account..."
      : formKind === "login"
        ? "Signing in..."
        : formKind === "password-reset-confirm"
          ? "Updating password..."
          : "Sending...";
  });
}

for (const toggle of document.querySelectorAll("[data-password-toggle]")) {
  toggle.addEventListener("click", () => {
    const input = document.getElementById(toggle.dataset.passwordToggle);
    const isVisible = input.type === "text";
    const fieldName = input.name === "password2" ? "confirm password" : "password";
    input.type = isVisible ? "password" : "text";
    toggle.textContent = isVisible ? "Show" : "Hide";
    toggle.setAttribute("aria-label", `${isVisible ? "Show" : "Hide"} ${fieldName}`);
    toggle.setAttribute("aria-pressed", String(!isVisible));
    input.focus();
  });
}

const securityInsights = [
  {
    text: "A pause before you click can prevent hours of recovery.",
    caption: "Pause, then verify",
  },
  {
    text: "Check where a link leads before you trust where it says it goes.",
    caption: "Verify the destination",
  },
  {
    text: "Unexpected urgency is a cue to slow down and ask a second question.",
    caption: "Notice the pressure",
  },
];

const heroMessages = [
  "Welcome to Clickwise",
  ...securityInsights.map((insight) => insight.text),
];

for (const rotator of document.querySelectorAll("[data-hero-rotator]")) {
  const steps = [...rotator.parentElement.querySelectorAll("[data-hero-step]")];
  let currentMessage = 0;

  function showMessage(index) {
    currentMessage = (index + heroMessages.length) % heroMessages.length;
    rotator.textContent = heroMessages[currentMessage];
    steps.forEach((step, stepIndex) => {
      step.setAttribute("aria-pressed", String(stepIndex === currentMessage));
    });
  }

  steps.forEach((step) => {
    step.addEventListener("click", () => {
      showMessage(Number(step.dataset.heroStep));
    });
  });

  if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    window.setInterval(() => {
      showMessage(currentMessage + 1);
    }, 60000);
  }
}

const quoteCarousel = document.querySelector("[data-quote-carousel]");
if (quoteCarousel) {
  const quoteText = quoteCarousel.querySelector("[data-quote-text]");
  const quoteCaption = quoteCarousel.querySelector("[data-quote-caption]");
  const quotePosition = quoteCarousel.querySelector("[data-quote-position]");
  const quoteDots = [...quoteCarousel.querySelectorAll("[data-quote-dot]")];
  let currentQuote = 0;

  function showQuote(index) {
    currentQuote = (index + securityInsights.length) % securityInsights.length;
    quoteText.textContent = securityInsights[currentQuote].text;
    quoteCaption.textContent = securityInsights[currentQuote].caption;
    quotePosition.textContent = `Insight ${currentQuote + 1} of ${securityInsights.length}`;
    quoteDots.forEach((dot, dotIndex) => {
      dot.setAttribute("aria-pressed", String(dotIndex === currentQuote));
    });
  }

  quoteCarousel.querySelector("[data-quote-previous]").addEventListener("click", () => {
    showQuote(currentQuote - 1);
  });
  quoteCarousel.querySelector("[data-quote-next]").addEventListener("click", () => {
    showQuote(currentQuote + 1);
  });
  quoteDots.forEach((dot) => {
    dot.addEventListener("click", () => {
      showQuote(Number(dot.dataset.quoteDot));
    });
  });
}

const signupPassword = document.querySelector("[data-auth-form='signup'] #id_password1");
if (signupPassword) {
  const meter = document.getElementById("password-strength");
  const label = document.querySelector("[data-strength-label]");
  signupPassword.addEventListener("input", () => {
    const length = signupPassword.value.length;
    const strength = length === 0 ? 0 : length < 8 ? 1 : length < 12 ? 2 : 3;
    const labels = ["Use 8 or more characters.", "Too short", "Fair", "Strong"];
    meter.dataset.strength = String(strength);
    meter.setAttribute("aria-valuenow", String(strength));
    meter.setAttribute("aria-valuetext", labels[strength]);
    label.textContent = labels[strength];
  });
}

for (const link of document.querySelectorAll("[data-policy-placeholder]")) {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    const form = link.closest(".auth-content").querySelector("[data-auth-form]");
    const message = form.querySelector("[data-form-message]");
    message.dataset.kind = "info";
    message.textContent = `${link.dataset.policyPlaceholder} will be added later.`;
    message.hidden = false;
  });
}
