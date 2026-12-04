const scenarios = [
  {
    title: "MoMo wrong-transfer alert",
    category: "Mobile money",
    kind: "Phishing",
    status: "Live",
    response: "38s",
    attempts: 186,
  },
  {
    title: "Courier customs fee",
    category: "Delivery",
    kind: "Phishing",
    status: "Live",
    response: "41s",
    attempts: 174,
  },
  {
    title: "Password expiry notice",
    category: "IT helpdesk",
    kind: "Phishing",
    status: "Live",
    response: "52s",
    attempts: 203,
  },
  {
    title: "November payslips available",
    category: "HR",
    kind: "Legitimate",
    status: "Live",
    response: "29s",
    attempts: 158,
  },
  {
    title: "Order shipped confirmation",
    category: "Shopping",
    kind: "Legitimate",
    status: "Review",
    response: "33s",
    attempts: 121,
  },
  {
    title: "MFA approval prompt",
    category: "Identity",
    kind: "Phishing",
    status: "Draft",
    response: "—",
    attempts: 0,
  },
];

const recentActivity = [
  { name: "Kwame Mensah", team: "Finance", round: "Round 14", score: "8/10" },
  { name: "Ama Boateng", team: "HR", round: "Round 14", score: "9/10" },
  { name: "Yaw Owusu", team: "IT", round: "Round 13", score: "7/10" },
  { name: "Efua Darko", team: "Sales", round: "Round 13", score: "10/10" },
];

const participationValues = {
  weekly: [31, 44, 37, 55, 49, 68, 72],
  monthly: [
    28, 35, 31, 42, 48, 44, 58, 65, 53, 47,
    39, 43, 52, 61, 58, 70, 76, 68, 61, 55,
    63, 72, 81, 75, 69, 78, 86, 74, 82, 91,
  ],
};

const redFlagData = {
  "this-month": [
    { label: "Sender domain", value: 35 },
    { label: "Link mismatch", value: 25 },
    { label: "Urgency", value: 20 },
    { label: "Greeting", value: 10 },
    { label: "Attachment", value: 10 },
  ],
  "last-month": [
    { label: "Sender domain", value: 30 },
    { label: "Link mismatch", value: 22 },
    { label: "Urgency", value: 23 },
    { label: "Greeting", value: 12 },
    { label: "Attachment", value: 13 },
  ],
};

const chartColors = ["#067BC2", "#84BCDA", "#D64045", "#241E4E", "#75A86D"];
const svgNamespace = "http://www.w3.org/2000/svg";
const scenarioList = document.querySelector("[data-scenario-list]");
const scenarioEmpty = document.querySelector("[data-scenario-empty]");
const scenarioTabs = [...document.querySelectorAll("[data-scenario-tab]")];
const activityList = document.querySelector("[data-activity-list]");
const activityEmpty = document.querySelector("[data-activity-empty]");
const searchQuery = { value: "" };
let selectedScenarioTab = "All";

function createSvgElement(tagName, attributes, text) {
  const element = document.createElementNS(svgNamespace, tagName);
  Object.entries(attributes || {}).forEach(([name, value]) => {
    element.setAttribute(name, String(value));
  });
  if (text !== undefined) {
    element.textContent = text;
  }
  return element;
}

function renderStatStates() {
  document.querySelectorAll("[data-stat-card]").forEach((card) => {
    const value = Number(card.dataset.statValue);
    if (value === 0) {
      card.dataset.zero = "true";
    } else {
      delete card.dataset.zero;
    }
    card.classList.remove("is-loading");
    card.setAttribute("aria-busy", "false");
  });
}

function matchesSearch(text) {
  return !searchQuery.value || text.toLowerCase().includes(searchQuery.value);
}

function filteredScenarios() {
  return scenarios.filter((scenario) => {
    const tabMatches = selectedScenarioTab === "All"
      || (selectedScenarioTab === "Draft"
        ? scenario.status === "Draft"
        : scenario.kind === selectedScenarioTab);
    const searchMatches = matchesSearch(
      `${scenario.title} ${scenario.category} ${scenario.kind} ${scenario.status}`,
    );
    return tabMatches && searchMatches;
  });
}

function closeScenarioMenus() {
  document.querySelectorAll(".row-menu:not([hidden])").forEach((menu) => {
    menu.hidden = true;
    menu.parentElement.querySelector("[data-row-menu]").setAttribute("aria-expanded", "false");
  });
}

function attachMenuBehavior(row, scenario) {
  const button = row.querySelector("[data-row-menu]");
  const menu = row.querySelector(".row-menu");
  const items = [...menu.querySelectorAll("[role='menuitem']")];
  const menuId = `scenario-menu-${scenarios.indexOf(scenario)}`;
  menu.id = menuId;
  button.setAttribute("aria-controls", menuId);
  button.setAttribute("aria-label", `More actions for ${scenario.title}`);
  button.addEventListener("click", () => {
    const open = button.getAttribute("aria-expanded") !== "true";
    closeScenarioMenus();
    menu.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    if (open) {
      items[0].focus();
    }
  });
  menu.addEventListener("keydown", (event) => {
    const currentIndex = items.indexOf(document.activeElement);
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      items[(currentIndex + step + items.length) % items.length].focus();
    } else if (event.key === "Home") {
      event.preventDefault();
      items[0].focus();
    } else if (event.key === "End") {
      event.preventDefault();
      items[items.length - 1].focus();
    }
  });
}

function createScenarioRow(scenario) {
  const template = document.getElementById("scenario-row-template");
  const row = template.content.firstElementChild.cloneNode(true);
  row.querySelector("[data-scenario-title]").textContent = scenario.title;
  row.querySelector("[data-scenario-category]").textContent = scenario.category;
  row.querySelector("[data-scenario-kind]").textContent = scenario.kind;
  row.querySelector("[data-scenario-time]").textContent = scenario.response;
  row.querySelector("[data-scenario-attempts]").textContent = String(scenario.attempts);
  const status = row.querySelector("[data-scenario-status]");
  status.textContent = scenario.status;
  status.dataset.status = scenario.status;
  attachMenuBehavior(row, scenario);
  return row;
}

function renderScenarios() {
  const visibleScenarios = filteredScenarios();
  scenarioList.replaceChildren(...visibleScenarios.map(createScenarioRow));
  scenarioList.setAttribute("aria-busy", "false");
  scenarioEmpty.hidden = visibleScenarios.length > 0;
  if (visibleScenarios.length === 0) {
    const isSearch = Boolean(searchQuery.value);
    document.querySelector("[data-scenario-empty-title]").textContent = isSearch
      ? "No matching scenarios"
      : `No ${selectedScenarioTab.toLowerCase()} scenarios yet`;
    document.querySelector("[data-scenario-empty-message]").textContent = isSearch
      ? "Try a different search term."
      : "Create a scenario to add a practice exercise to this library.";
  }
}

function selectScenarioTab(tab, focus) {
  selectedScenarioTab = tab.dataset.scenarioTab;
  scenarioTabs.forEach((item) => {
    const selected = item === tab;
    item.classList.toggle("is-selected", selected);
    item.setAttribute("aria-selected", String(selected));
    item.tabIndex = selected ? 0 : -1;
  });
  scenarioList.setAttribute("aria-labelledby", tab.id);
  if (focus) {
    tab.focus();
  }
  renderScenarios();
}

scenarioTabs.forEach((tab) => {
  tab.addEventListener("click", () => selectScenarioTab(tab, false));
  tab.addEventListener("keydown", (event) => {
    const currentIndex = scenarioTabs.indexOf(tab);
    let nextIndex;
    if (event.key === "ArrowRight") {
      nextIndex = (currentIndex + 1) % scenarioTabs.length;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (currentIndex - 1 + scenarioTabs.length) % scenarioTabs.length;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = scenarioTabs.length - 1;
    }
    if (nextIndex !== undefined) {
      event.preventDefault();
      selectScenarioTab(scenarioTabs[nextIndex], true);
    }
  });
});

window.addEventListener("clickwise-search", (event) => {
  searchQuery.value = event.detail.query;
  renderScenarios();
  renderActivity();
});

document.addEventListener("click", (event) => {
  const target = event.target instanceof Element ? event.target : null;
  if (target && target.closest("[data-row-action]")) {
    const menu = target.closest(".row-menu");
    const button = menu.parentElement.querySelector("[data-row-menu]");
    closeScenarioMenus();
    button.focus();
  } else if (target && !target.closest(".row-actions")) {
    closeScenarioMenus();
  }
});

function createActivityRow(person) {
  const template = document.getElementById("activity-row-template");
  const row = template.content.firstElementChild.cloneNode(true);
  const initials = person.name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("");
  row.querySelector("[data-activity-initials]").textContent = initials;
  row.querySelector("[data-activity-name]").textContent = person.name;
  row.querySelector("[data-activity-team]").textContent = person.team;
  row.querySelector("[data-activity-round]").textContent = person.round;
  row.querySelector("[data-activity-score]").textContent = person.score;
  return row;
}

function renderActivity() {
  const visiblePeople = recentActivity.filter((person) =>
    matchesSearch(`${person.name} ${person.team} ${person.round} ${person.score}`),
  );
  activityList.replaceChildren(...visiblePeople.map(createActivityRow));
  activityEmpty.hidden = visiblePeople.length > 0;
  if (visiblePeople.length === 0) {
    activityEmpty.querySelector("[data-activity-empty-message]").textContent = searchQuery.value
      ? "No participants match your search."
      : "No recent activity yet.";
  }
}

function formatChartDate(date) {
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

function getChartDates(count) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Array.from({ length: count }, (_, index) => {
    const date = new Date(today);
    date.setDate(today.getDate() - (count - index - 1));
    return date;
  });
}

function getSmoothPath(points) {
  return points.reduce((path, point, index) => {
    if (index === 0) {
      return `M ${point.x} ${point.y}`;
    }
    const previous = points[index - 1];
    const offset = (point.x - previous.x) * 0.42;
    return `${path} C ${previous.x + offset} ${previous.y}, ${point.x - offset} ${point.y}, ${point.x} ${point.y}`;
  }, "");
}

function addLineChartLabels(svg, values, dates, bounds, maxValue) {
  const ticks = [0, 25, 50, 75, 100].map((value) => Math.round((value / 100) * maxValue));
  ticks.forEach((tick, index) => {
    const y = bounds.bottom - (index / (ticks.length - 1)) * (bounds.bottom - bounds.top);
    svg.append(createSvgElement("line", {
      class: "chart-grid-line",
      x1: bounds.left,
      x2: bounds.right,
      y1: y,
      y2: y,
    }));
    svg.append(createSvgElement("text", {
      class: "chart-axis-label",
      x: bounds.left - 10,
      y: y + 4,
      "text-anchor": "end",
    }, String(tick)));
  });

  const labelCount = Math.min(5, dates.length);
  for (let index = 0; index < labelCount; index += 1) {
    const dataIndex = Math.round((index / (labelCount - 1)) * (dates.length - 1));
    const x = bounds.left + (dataIndex / (values.length - 1)) * (bounds.right - bounds.left);
    svg.append(createSvgElement("text", {
      class: "chart-date-label",
      x,
      y: bounds.bottom + 27,
      "text-anchor": index === 0 ? "start" : index === labelCount - 1 ? "end" : "middle",
    }, formatChartDate(dates[dataIndex])));
  }
}

function renderParticipation(period) {
  const values = participationValues[period];
  const svg = document.querySelector("[data-participation-chart]");
  const canvas = document.querySelector("[data-participation-canvas]");
  const loading = document.querySelector("[data-participation-loading]");
  const empty = document.querySelector("[data-participation-empty]");
  const description = document.getElementById("participation-description");
  const count = values.length;
  loading.hidden = true;

  if (count === 0) {
    canvas.hidden = true;
    empty.hidden = false;
    return;
  }

  canvas.hidden = false;
  empty.hidden = true;
  svg.replaceChildren();
  svg.setAttribute("aria-busy", "false");
  const bounds = { left: 52, right: 620, top: 24, bottom: 232 };
  const maxValue = Math.max(100, Math.ceil(Math.max(...values) / 25) * 25);
  const dates = getChartDates(count);
  const points = values.map((value, index) => ({
    x: bounds.left + (index / (count - 1)) * (bounds.right - bounds.left),
    y: bounds.bottom - (value / maxValue) * (bounds.bottom - bounds.top),
    value,
  }));
  const linePath = getSmoothPath(points);
  const areaPath = `${linePath} L ${bounds.right} ${bounds.bottom} L ${bounds.left} ${bounds.bottom} Z`;
  const defs = createSvgElement("defs");
  const gradient = createSvgElement("linearGradient", {
    id: "participation-fill",
    x1: "0",
    x2: "0",
    y1: "0",
    y2: "1",
  });
  gradient.append(
    createSvgElement("stop", { offset: "0%", "stop-color": "#84BCDA", "stop-opacity": "0.5" }),
    createSvgElement("stop", { offset: "100%", "stop-color": "#84BCDA", "stop-opacity": "0.02" }),
  );
  defs.append(gradient);
  svg.append(defs);
  addLineChartLabels(svg, values, dates, bounds, maxValue);
  svg.append(createSvgElement("path", { class: "chart-area", d: areaPath }));
  svg.append(createSvgElement("path", { class: "chart-line", d: linePath }));

  const hoverGroup = createSvgElement("g", { visibility: "hidden", "aria-hidden": "true" });
  const guide = createSvgElement("line", {
    class: "chart-hover-guide",
    x1: bounds.left,
    x2: bounds.left,
    y1: bounds.top,
    y2: bounds.bottom,
  });
  const dot = createSvgElement("circle", {
    class: "chart-hover-dot",
    cx: bounds.left,
    cy: bounds.bottom,
    r: 5,
  });
  const tooltip = createSvgElement("g");
  const tooltipBox = createSvgElement("rect", {
    class: "chart-tooltip-box",
    x: 0,
    y: 0,
    width: 130,
    height: 28,
    rx: 8,
  });
  const tooltipText = createSvgElement("text", {
    class: "chart-tooltip-text",
    x: 10,
    y: 18,
  });
  tooltip.append(tooltipBox, tooltipText);
  hoverGroup.append(guide, dot, tooltip);
  svg.append(hoverGroup);

  svg.addEventListener("pointermove", (event) => {
    const rect = svg.getBoundingClientRect();
    if (rect.width === 0) {
      return;
    }
    const chartX = ((event.clientX - rect.left) / rect.width) * 640;
    const fraction = Math.max(0, Math.min(1, (chartX - bounds.left) / (bounds.right - bounds.left)));
    const index = Math.round(fraction * (points.length - 1));
    const point = points[index];
    guide.setAttribute("x1", String(point.x));
    guide.setAttribute("x2", String(point.x));
    dot.setAttribute("cx", String(point.x));
    dot.setAttribute("cy", String(point.y));
    tooltip.setAttribute("transform", `translate(${Math.min(bounds.right - 130, Math.max(bounds.left, point.x - 65))} ${Math.max(bounds.top, point.y - 38)})`);
    tooltipText.textContent = `${point.value} rounds · ${formatChartDate(dates[index])}`;
    hoverGroup.setAttribute("visibility", "visible");
  });
  svg.addEventListener("pointerleave", () => {
    hoverGroup.setAttribute("visibility", "hidden");
  });

  description.textContent = `${period === "weekly" ? "Weekly" : "Monthly"} participation chart with ${count} dates. The latest value is ${values[count - 1]} rounds.`;
}

function renderRedFlags(period) {
  const entries = redFlagData[period];
  const svg = document.querySelector("[data-red-flags-chart]");
  const content = document.querySelector("[data-red-flags-content]");
  const loading = document.querySelector("[data-red-flags-loading]");
  const empty = document.querySelector("[data-red-flags-empty]");
  const legend = document.querySelector("[data-red-flags-legend]");
  loading.hidden = true;

  if (entries.length === 0) {
    content.hidden = true;
    empty.hidden = false;
    return;
  }

  content.hidden = false;
  empty.hidden = true;
  svg.replaceChildren();
  legend.replaceChildren();
  const circumference = 2 * Math.PI * 72;
  let offset = 0;
  entries.forEach((entry, index) => {
    const length = (entry.value / 100) * circumference;
    const visibleLength = Math.max(0, length - 3);
    const circle = createSvgElement("circle", {
      class: `donut-segment flag-color-${index}`,
      cx: 110,
      cy: 110,
      r: 72,
      "stroke-dasharray": `${visibleLength} ${circumference - visibleLength}`,
      "stroke-dashoffset": -offset,
      stroke: chartColors[index],
      transform: "rotate(-90 110 110)",
    });
    svg.append(circle);
    offset += length;

    const item = document.createElement("li");
    const swatch = document.createElement("span");
    const label = document.createElement("span");
    const value = document.createElement("strong");
    swatch.className = `legend-swatch flag-color-${index}`;
    swatch.setAttribute("aria-hidden", "true");
    label.textContent = entry.label;
    value.textContent = `${entry.value}%`;
    item.append(swatch, label, value);
    legend.append(item);
  });
  svg.setAttribute(
    "aria-label",
    `${period === "this-month" ? "This month" : "Last month"} missed red flags: ${entries.map((entry) => `${entry.label} ${entry.value}%`).join(", ")}.`,
  );
}

function initializeMenus() {
  document.querySelectorAll("[data-participation-period]").forEach((select) => {
    select.addEventListener("change", () => renderParticipation(select.value));
  });
  document.querySelectorAll("[data-red-flags-period]").forEach((select) => {
    select.addEventListener("change", () => renderRedFlags(select.value));
  });
}

document.querySelectorAll("[data-stat-card]").forEach((card) => {
  card.classList.add("is-loading");
  card.setAttribute("aria-busy", "true");
});

requestAnimationFrame(() => {
  renderStatStates();
  renderScenarios();
  renderActivity();
  renderParticipation(document.querySelector("[data-participation-period]").value);
  renderRedFlags(document.querySelector("[data-red-flags-period]").value);
  initializeMenus();
});
