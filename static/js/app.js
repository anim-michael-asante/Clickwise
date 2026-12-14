const sidebar = document.getElementById("app-sidebar");
const sidebarToggle = document.querySelector("[data-open-sidebar]");
const sidebarOverlay = document.querySelector("[data-close-sidebar]");
const dashboardContent = document.querySelector("[data-dashboard-content]");
const comingSoonView = document.querySelector("[data-coming-soon-view]");
const notificationButton = document.querySelector("[data-notifications]");
const notificationPanel = document.getElementById("notification-panel");
const toastRegion = document.querySelector(".toast-region");

function closeSidebar(returnFocus) {
  document.body.classList.remove("sidebar-open");
  if (sidebarToggle) {
    sidebarToggle.setAttribute("aria-expanded", "false");
    if (returnFocus) {
      sidebarToggle.focus();
    }
  }
  if (sidebarOverlay) {
    sidebarOverlay.hidden = true;
  }
}

if (sidebarToggle && sidebar && sidebarOverlay) {
  sidebarToggle.addEventListener("click", () => {
    if (document.body.classList.contains("sidebar-open")) {
      closeSidebar(false);
      return;
    }
    document.body.classList.add("sidebar-open");
    sidebarToggle.setAttribute("aria-expanded", "true");
    sidebarOverlay.hidden = false;
    sidebar.querySelector(".sidebar-link").focus();
  });
  sidebarOverlay.addEventListener("click", () => closeSidebar(true));
  window.addEventListener("resize", () => {
    if (window.innerWidth >= 1024) {
      closeSidebar(false);
    }
  });
}

function setActiveSection(section) {
  document.querySelectorAll(".sidebar-link[data-section]").forEach((link) => {
    const active = link.dataset.section.toLowerCase() === section.toLowerCase();
    link.classList.toggle("is-active", active);
    if (active) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
}

function showComingSoon(section) {
  const title = document.querySelector("[data-coming-soon-title]");
  const description = document.querySelector("[data-coming-soon-description]");
  if (!dashboardContent || !comingSoonView || !title || !description) {
    return;
  }
  dashboardContent.hidden = true;
  comingSoonView.hidden = false;
  title.textContent = section;
  description.textContent = `${section} tools are coming soon. Your dashboard is still available.`;
  setActiveSection(section);
}

function showDashboard() {
  if (dashboardContent && comingSoonView) {
    dashboardContent.hidden = false;
    comingSoonView.hidden = true;
  }
  setActiveSection("dashboard");
}

document.addEventListener("click", (event) => {
  const target = event.target instanceof Element ? event.target : null;
  if (!target) {
    return;
  }

  const sectionLink = target.closest("[data-section]");
  if (sectionLink) {
    const section = sectionLink.dataset.section;
    if (["participants", "learning library", "reports"].includes(section.toLowerCase())) {
      return;
    }
    if (dashboardContent && comingSoonView) {
      event.preventDefault();
      if (section.toLowerCase() === "dashboard") {
        showDashboard();
      } else {
        showComingSoon(section);
      }
      closeSidebar(false);
    }
    return;
  }

  if (target.closest("[data-back-dashboard]")) {
    showDashboard();
    return;
  }

  if (target.closest("[data-create-scenario]")) {
    showToast("Scenario creation will be available when scenario management launches.");
    return;
  }

  if (target.closest("[data-panel-more]")) {
    showToast("You are viewing the latest activity.");
    return;
  }

  const rowAction = target.closest("[data-row-action]");
  if (rowAction) {
    showToast(`${rowAction.dataset.rowAction} is not available yet.`);
  }
});

function showToast(message, kind) {
  if (!toastRegion) {
    return;
  }
  const toast = document.createElement("div");
  const text = document.createElement("p");
  const dismiss = document.createElement("button");
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");

  toast.className = "toast";
  toast.setAttribute("role", kind === "error" ? "alert" : "status");
  if (kind) {
    toast.dataset.kind = kind;
  }
  text.textContent = message;
  dismiss.type = "button";
  dismiss.setAttribute("aria-label", "Dismiss message");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  path.setAttribute("d", "m18 6-12 12M6 6l12 12");
  icon.append(path);
  dismiss.append(icon);
  dismiss.addEventListener("click", () => toast.remove());
  toast.append(text, dismiss);
  toastRegion.append(toast);
  window.setTimeout(() => toast.remove(), 6000);
}

if (notificationButton && notificationPanel) {
  notificationButton.addEventListener("click", () => {
    const open = notificationButton.getAttribute("aria-expanded") !== "true";
    notificationButton.setAttribute("aria-expanded", String(open));
    notificationPanel.hidden = !open;
  });
}

document.addEventListener("click", (event) => {
  const target = event.target instanceof Element ? event.target : null;
  if (
    notificationButton &&
    notificationPanel &&
    target &&
    !target.closest(".notification-wrap")
  ) {
    notificationButton.setAttribute("aria-expanded", "false");
    notificationPanel.hidden = true;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    if (notificationButton && notificationPanel && !notificationPanel.hidden) {
      notificationPanel.hidden = true;
      notificationButton.setAttribute("aria-expanded", "false");
      notificationButton.focus();
    }
    if (document.body.classList.contains("sidebar-open")) {
      closeSidebar(true);
    }
    document.querySelectorAll(".row-menu:not([hidden])").forEach((menu) => {
      menu.hidden = true;
      const menuButton = menu.parentElement.querySelector("[data-row-menu]");
      menuButton.setAttribute("aria-expanded", "false");
      menuButton.focus();
    });
  }
  if (
    event.key === "/" &&
    !event.ctrlKey &&
    !event.metaKey &&
    !event.altKey &&
    !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)
  ) {
    const search = document.querySelector("[data-dashboard-search]");
    if (search) {
      event.preventDefault();
      search.focus();
    }
  }
});

const topbarGreeting = document.querySelector("[data-display-name]");
if (topbarGreeting) {
  const displayName = topbarGreeting.dataset.displayName.trim() || "Admin";
  const currentHour = new Date().getHours();
  const greeting = currentHour < 12
    ? "Good morning"
    : currentHour < 18
      ? "Good afternoon"
      : "Good evening";
  const greetingHeading = topbarGreeting.querySelector("[data-greeting]");
  if (greetingHeading) {
    greetingHeading.textContent = `${greeting}, ${displayName}`;
  }

  const nameParts = displayName
    .split(/\s+/)
    .filter(Boolean);
  const initials = nameParts.length > 1
    ? nameParts.slice(0, 2).map((part) => part[0].toUpperCase()).join("")
    : (nameParts[0] || "Admin").slice(0, 2).toUpperCase();
  const avatarInitials = document.querySelector("[data-avatar-initials]");
  if (avatarInitials) {
    avatarInitials.textContent = initials;
    avatarInitials.parentElement.setAttribute("aria-label", `${displayName} initials`);
  }
}

const dashboardSearch = document.querySelector("[data-dashboard-search]");
if (dashboardSearch) {
  dashboardSearch.addEventListener("input", () => {
    window.dispatchEvent(new CustomEvent("clickwise-search", {
      detail: { query: dashboardSearch.value.trim().toLowerCase() },
    }));
  });
}

document.addEventListener("submit", (event) => {
  const form = event.target.closest("form[data-confirm-submit]");
  if (!form || form.dataset.confirmed === "true") return;
  if (!window.confirm(form.dataset.confirmSubmit)) {
    event.preventDefault();
    return;
  }
  form.dataset.confirmed = "true";
});
