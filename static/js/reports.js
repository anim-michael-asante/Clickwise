const controllers = new WeakMap();
const chartPalettes = {
  primary: "--color-primary",
  secondary: "--color-sky",
  correct: "--color-green",
  correctBorder: "--color-green-deep",
  incorrect: "--color-danger",
  text: "--color-amethyst",
  muted: "--color-muted",
  surface: "--color-surface",
  border: "--color-border",
};

const getReportForm = () => document.querySelector(".reports-filters");
const getKpiRegion = () => document.querySelector("#reports-kpi-region");

const updateCustomRange = (form) => {
  const rangeSelect = form.querySelector("#id_date_range");
  const customRange = form.querySelector("[data-custom-date-range]");
  const showCustomRange = rangeSelect.value === "custom";
  customRange.hidden = !showCustomRange;
  customRange.querySelectorAll("input").forEach((input) => {
    input.disabled = !showCustomRange;
    input.required = showCustomRange;
  });
};

const readColor = (token) => getComputedStyle(document.documentElement)
  .getPropertyValue(token)
  .trim();

const withAlpha = (color, opacity) => {
  const hex = color.replace("#", "");
  const value = hex.length === 3
    ? hex.split("").map((character) => character + character).join("")
    : hex;
  const number = Number.parseInt(value, 16);
  const red = (number >> 16) & 255;
  const green = (number >> 8) & 255;
  const blue = number & 255;
  return `rgba(${red}, ${green}, ${blue}, ${opacity})`;
};

const datasetColors = (label, index) => {
  const lowerLabel = label.toLowerCase();
  if (lowerLabel.includes("incorrect") || lowerLabel.includes("missed")) {
    return readColor(chartPalettes.incorrect);
  }
  if (lowerLabel.includes("correct")) {
    return readColor(chartPalettes.correct);
  }
  if (lowerLabel.includes("active users")) {
    return readColor(chartPalettes.secondary);
  }
  if (lowerLabel.includes("points")) {
    return readColor(chartPalettes.primary);
  }
  return [
    readColor(chartPalettes.primary),
    readColor(chartPalettes.secondary),
    readColor(chartPalettes.text),
  ][index % 3];
};

const setCardState = (card, state) => {
  card.querySelector("[data-chart-loading]").hidden = state !== "loading";
  card.querySelector("[data-chart-empty]").hidden = state !== "empty";
  card.querySelector("[data-chart-error]").hidden = state !== "error";
  card.querySelector("[data-chart-canvas]").hidden = state !== "ready";
  card.setAttribute("aria-busy", String(state === "loading"));
};

const destroyReportCharts = (root = document) => {
  root.querySelectorAll("[data-report-chart]").forEach((card) => {
    controllers.get(card)?.abort();
    const canvas = card.querySelector("[data-chart-canvas]");
    window.Chart?.getChart(canvas)?.destroy();
  });
};

const chartOptions = (card, data) => {
  const chartType = card.dataset.chartType;
  const horizontal = chartType === "horizontal-bar";
  const dualAxis = chartType === "dual-line";
  const percent = card.dataset.chartAxis === "percent";
  const isDonut = chartType === "doughnut";
  const labels = readColor(chartPalettes.text);
  const grid = withAlpha(readColor(chartPalettes.border), 0.65);
  const colors = data.datasets.map((dataset, index) => datasetColors(dataset.label, index));
  const chartDatasets = data.datasets.map((dataset, index) => {
    const color = colors[index];
    const borderColor = dataset.label.toLowerCase().includes("correct")
      ? readColor(chartPalettes.correctBorder)
      : color;
    const result = {
      ...dataset,
      backgroundColor: chartType === "line" || dualAxis
        ? withAlpha(color, 0.12)
        : color,
      borderColor,
      borderWidth: chartType === "doughnut" ? 2 : 1,
      borderDash: chartType === "line" ? [[0], [5, 4], [2, 3]][index % 3] : [],
      hoverOffset: chartType === "doughnut" ? 6 : 0,
    };
    if (chartType === "line" || dualAxis) {
      result.fill = false;
      result.tension = 0.25;
      result.pointRadius = 3;
      result.pointStyle = ["circle", "rect", "triangle"][index % 3];
      result.borderWidth = 2;
    }
    if (dualAxis) {
      result.yAxisID = index === 0 ? "y" : "y1";
    }
    return result;
  });
  const scales = isDonut ? {} : {
    x: {
      beginAtZero: horizontal || chartType === "bar",
      title: {
        display: true,
        text: card.dataset.xTitle,
        color: labels,
      },
      grid: { color: grid },
      ticks: {
        color: labels,
        callback: percent && horizontal ? (value) => `${value}%` : undefined,
      },
    },
    y: {
      beginAtZero: !horizontal,
      max: percent && !horizontal ? 100 : undefined,
      title: {
        display: true,
        text: card.dataset.yTitle,
        color: labels,
      },
      grid: { color: grid },
      ticks: {
        color: labels,
        callback: percent && !horizontal ? (value) => `${value}%` : undefined,
      },
    },
  };
  if (dualAxis) {
    scales.y1 = {
      beginAtZero: true,
      position: "right",
      title: { display: true, text: "Active users", color: labels },
      grid: { drawOnChartArea: false, color: grid },
      ticks: { color: labels, precision: 0 },
    };
    scales.y.title.text = "Points earned";
  }

  return {
    type: isDonut ? "doughnut" : chartType === "line" || dualAxis ? "line" : "bar",
    data: {
      labels: data.labels,
      datasets: chartDatasets,
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      indexAxis: horizontal ? "y" : "x",
      animation: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? false
        : { duration: 250 },
      interaction: { intersect: false, mode: "index" },
      plugins: {
        legend: {
          display: data.datasets.length > 1 || isDonut,
          labels: {
            color: labels,
            usePointStyle: true,
            padding: 16,
          },
        },
        tooltip: {
          callbacks: {
            label(context) {
              const suffix = percent
                ? "%"
                : context.dataset.label.toLowerCase().includes("users")
                  ? " users"
                  : context.dataset.label.toLowerCase().includes("points")
                    ? " points"
                    : " attempts";
              return `${context.dataset.label}: ${context.formattedValue}${suffix}`;
            },
          },
        },
      },
      scales,
    },
  };
};

const loadChart = async (card) => {
  const canvas = card.querySelector("[data-chart-canvas]");
  if (!window.Chart) {
    card.querySelector("[data-chart-error-message]").textContent =
      "Chart support could not be loaded. Refresh the page to retry.";
    setCardState(card, "error");
    return;
  }

  controllers.get(card)?.abort();
  const controller = new AbortController();
  controllers.set(card, controller);
  window.Chart.getChart(canvas)?.destroy();
  setCardState(card, "loading");

  const form = getReportForm();
  const query = form ? new URLSearchParams(new FormData(form)) : new URLSearchParams();
  const granularity = card.querySelector("[data-chart-granularity]");
  if (granularity) {
    query.set("granularity", granularity.value);
  }
  const url = new URL(card.dataset.chartUrl, window.location.origin);
  query.forEach((value, key) => url.searchParams.set(key, value));

  try {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: { "X-Requested-With": "XMLHttpRequest" },
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error("Chart data could not be loaded.");
    }
    const data = await response.json();
    if (!card.isConnected) {
      return;
    }
    if (!data.has_data) {
      card.querySelector("[data-chart-summary]").textContent = data.summary;
      setCardState(card, "empty");
      return;
    }
    card.querySelector("[data-chart-summary]").textContent = data.summary;
    setCardState(card, "ready");
    new window.Chart(canvas, chartOptions(card, data));
  } catch (error) {
    if (error.name === "AbortError" || !card.isConnected) {
      return;
    }
    card.querySelector("[data-chart-error-message]").textContent =
      "Chart data could not be loaded. Check your connection and retry.";
    setCardState(card, "error");
  }
};

const initializeCharts = (root = document) => {
  root.querySelectorAll("[data-report-chart]").forEach((card) => {
    loadChart(card);
  });
};

document.body.addEventListener("change", (event) => {
  const form = event.target.closest(".reports-filters");
  if (form) {
    updateCustomRange(form);
    return;
  }
  const granularity = event.target.closest("[data-chart-granularity]");
  if (granularity) {
    loadChart(granularity.closest("[data-report-chart]"));
  }
}, true);

document.body.addEventListener("click", (event) => {
  const retry = event.target.closest("[data-chart-retry]");
  if (retry) {
    loadChart(retry.closest("[data-report-chart]"));
  }
});

document.body.addEventListener("htmx:beforeRequest", (event) => {
  if (event.detail.elt?.matches(".reports-filters")) {
    document.querySelector("#reports-dashboard-content")?.setAttribute("aria-busy", "true");
  }
});

document.body.addEventListener("htmx:beforeSwap", (event) => {
  if (event.detail.target?.id === "reports-dashboard-content") {
    destroyReportCharts(event.detail.target);
  }
  if (event.detail.xhr.status === 503 && event.detail.target?.id.startsWith("reminder-status-")) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
  if (event.detail.elt?.matches(".reports-filters") && event.detail.xhr.status === 400) {
    event.detail.shouldSwap = true;
    event.detail.isError = false;
  }
});

document.body.addEventListener("htmx:afterSwap", (event) => {
  if (event.detail.target?.id === "reports-dashboard-content") {
    event.detail.target.setAttribute("aria-busy", "false");
    const form = getReportForm();
    if (form) {
      updateCustomRange(form);
    }
  }
  initializeCharts(event.detail.target || document);
});

const isReportRequest = (event) => event.detail.elt?.matches(".reports-filters");
const showRequestError = (event) => {
  if (!isReportRequest(event)) {
    return;
  }
  const region = getKpiRegion();
  if (!region) {
    return;
  }
  document.querySelector("#reports-dashboard-content")?.setAttribute("aria-busy", "false");
  const message = document.createElement("p");
  message.className = "reports-filter-error";
  message.setAttribute("role", "alert");
  message.textContent = "Reports could not be updated. Check your connection and retry.";
  const retry = document.createElement("button");
  retry.className = "secondary-button";
  retry.type = "button";
  retry.textContent = "Retry";
  retry.addEventListener("click", () => window.htmx.trigger(getReportForm(), "change"));
  region.replaceChildren(message, retry);
};

document.body.addEventListener("htmx:sendError", showRequestError);
document.body.addEventListener("htmx:responseError", showRequestError);

const initialForm = getReportForm();
if (initialForm) {
  updateCustomRange(initialForm);
  initializeCharts();
}
