const controllers = new WeakMap();
const payloads = new WeakMap();
const palette = {
  primary: "--color-primary", sky: "--color-sky", correct: "--color-green",
  correctBorder: "--color-green-deep", incorrect: "--color-danger",
  text: "--color-amethyst", muted: "--color-muted", border: "--color-border",
};
const color = (key) => getComputedStyle(document.documentElement).getPropertyValue(palette[key]).trim();
const alpha = (hex, opacity) => {
  const value = hex.replace("#", "");
  const full = value.length === 3 ? value.split("").map((c) => c + c).join("") : value;
  const n = Number.parseInt(full, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${opacity})`;
};
const getReportForm = () => document.querySelector(".reports-filters");

const updateCustomRange = (form) => {
  const select = form.querySelector("#id_date_range");
  const fields = form.querySelector("[data-custom-date-range]");
  if (!select || !fields) return;
  fields.hidden = select.value !== "custom";
  fields.querySelectorAll("input").forEach((input) => {
    input.disabled = fields.hidden;
    input.required = !fields.hidden;
  });
};

const setState = (card, state) => {
  const show = (selector, yes) => { const node = card.querySelector(selector); if (node) node.hidden = !yes; };
  show("[data-chart-loading]", state === "loading");
  show("[data-chart-empty]", state === "empty");
  show("[data-chart-error]", state === "error");
  show("[data-chart-sparse]", state === "sparse");
  show("[data-chart-visual]", state === "ready");
  card.setAttribute("aria-busy", String(state === "loading"));
};

const destroyCard = (card) => {
  controllers.get(card)?.abort();
  card.querySelectorAll("canvas").forEach((canvas) => window.Chart?.getChart(canvas)?.destroy());
};
const destroyCharts = (root = document) => root.querySelectorAll("[data-report-chart]").forEach(destroyCard);

const visibleDatasets = (data) => data.datasets.filter((ds) => ds.data.some((v) => v !== null && v !== undefined));
const categoryName = (label) => {
  if (/^\d{4}-\d{2}-\d{2}$/.test(label)) return new Date(`${label}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  return label;
};
const seriesColor = (label) => {
  const lower = label.toLowerCase();
  if (lower.includes("incorrect") || lower.includes("missed")) return color("incorrect");
  if (lower.includes("correct")) return color("correct");
  if (lower.includes("active")) return color("sky");
  if (lower.includes("progress")) return color("sky");
  if (lower.includes("points")) return color("primary");
  return color("primary");
};

const countPlugin = {
  id: "reportsBarValues",
  afterDatasetsDraw(chart) {
    if (chart.config.type !== "bar") return;
    const { ctx } = chart;
    ctx.save(); ctx.fillStyle = color("text"); ctx.font = "12px sans-serif";
    chart.data.datasets.forEach((dataset, i) => {
      const meta = chart.getDatasetMeta(i);
      meta.data.forEach((bar, j) => {
        const value = dataset.data[j]; if (value == null) return;
        const props = bar.getProps(["x", "y"], true);
        ctx.textAlign = chart.options.indexAxis === "y" ? "left" : "center";
        ctx.textBaseline = chart.options.indexAxis === "y" ? "middle" : "bottom";
        ctx.fillText(String(value), props.x + (chart.options.indexAxis === "y" ? 5 : 0), props.y - (chart.options.indexAxis === "y" ? 0 : 4));
      });
    });
    ctx.restore();
  },
};
const doughnutPlugin = {
  id: "reportsDonutLabels",
  afterDraw(chart) {
    if (chart.config.type !== "doughnut") return;
    const values = chart.data.datasets[0]?.data || [];
    const total = values.reduce((sum, value) => sum + (Number(value) || 0), 0);
    const { ctx, chartArea } = chart;
    if (!chartArea) return;
    const cx = (chartArea.left + chartArea.right) / 2; const cy = (chartArea.top + chartArea.bottom) / 2;
    ctx.save(); ctx.textAlign = "center"; ctx.fillStyle = color("text");
    ctx.font = "600 17px sans-serif"; ctx.fillText(`${total} attempts`, cx, cy + 4);
    const meta = chart.getDatasetMeta(0);
    meta.data.forEach((arc, index) => {
      if (!total || !values[index]) return;
      const p = arc.getProps(["x", "y", "startAngle", "endAngle", "innerRadius", "outerRadius"], true);
      const angle = (p.startAngle + p.endAngle) / 2; const radius = (p.innerRadius + p.outerRadius) / 2;
      ctx.fillStyle = color("text"); ctx.font = "600 11px sans-serif";
      ctx.fillText(`${Math.round(values[index] * 100 / total)}%`, p.x + Math.cos(angle) * radius, p.y + Math.sin(angle) * radius);
    });
    ctx.restore();
  },
};

const chartOptions = (card, data, forcedType = null) => {
  const original = card.dataset.chartType;
  const horizontal = original === "horizontal-bar";
  const percent = card.dataset.chartAxis === "percent";
  const isDonut = original === "doughnut";
  const labelsColor = color("text");
  const categoricalAxis = horizontal ? "y" : "x";
  const valueAxis = horizontal ? "x" : "y";
  const datasets = data.datasets.map((dataset) => {
    const correct = dataset.label.toLowerCase().includes("correct");
    const isLine = forcedType === "line" || original === "line";
    let backgroundColor = seriesColor(dataset.label);
    if (isDonut) backgroundColor = [color("correct"), color("incorrect"), color("sky")];
    return {
      ...dataset,
      backgroundColor: isLine ? alpha(backgroundColor, 0.12) : backgroundColor,
      borderColor: isDonut ? [color("correctBorder"), color("incorrect"), color("sky")] : correct ? color("correctBorder") : backgroundColor,
      borderWidth: isDonut ? 2 : isLine ? 2 : 1,
      pointStyle: "circle", pointRadius: isLine ? 3 : undefined, tension: isLine ? 0.25 : undefined,
      fill: false,
    };
  });
  const labels = data.labels;
  const max = Math.max(0, ...datasets.flatMap((ds) => ds.data.filter(Number.isFinite)));
  const countAxis = !percent;
  const scales = isDonut ? {} : {
    [categoricalAxis]: {
      type: "category", offset: horizontal || original === "bar", title: { display: true, text: card.dataset[horizontal ? "yTitle" : "xTitle"], color: labelsColor },
      grid: { color: alpha(color("border"), 0.65) },
      ticks: { color: labelsColor, callback(value) { const label = this.getLabelForValue(value); return original === "line" ? categoryName(label) : label.length > 24 ? `${label.slice(0, 21)}…` : label; } },
    },
    [valueAxis]: {
      type: "linear", beginAtZero: true, max: percent ? 100 : undefined,
      title: { display: true, text: card.dataset[horizontal ? "xTitle" : "yTitle"], color: labelsColor },
      grid: { color: alpha(color("border"), 0.65) },
      ticks: { color: labelsColor, precision: countAxis ? 0 : undefined, stepSize: countAxis && max <= 5 ? 1 : undefined, callback: percent ? (v) => `${v}%` : undefined },
    },
  };
  const options = {
    responsive: true, maintainAspectRatio: false, indexAxis: horizontal ? "y" : "x",
    animation: matchMedia("(prefers-reduced-motion: reduce)").matches ? false : { duration: 200 },
    interaction: { intersect: false, mode: "nearest" },
    plugins: {
      legend: { display: isDonut || datasets.length > 1, labels: { color: labelsColor, usePointStyle: true, pointStyle: "circle", padding: 12 } },
      tooltip: { callbacks: {
        title(items) { const idx = items[0]?.dataIndex; return idx == null ? "" : labels[idx]; },
        label(ctx) { const value = Number(ctx.raw) || 0; const total = ctx.dataset.data.reduce((s, n) => s + (Number(n) || 0), 0); const suffix = percent ? "%" : ` (${total ? Math.round(value * 100 / total) : 0}% of series)`; return `${ctx.dataset.label}: ${value}${suffix}`; },
      } },
    }, scales,
  };
  if (original === "horizontal-bar") options.datasets = { bar: { maxBarThickness: 30, categoryPercentage: 0.78, barPercentage: 0.9 } };
  return { type: forcedType || (isDonut ? "doughnut" : original === "line" ? "line" : "bar"), data: { labels, datasets }, options, plugins: [countPlugin, doughnutPlugin] };
};

const buildTable = (card, data) => {
  const host = card.querySelector("[data-chart-table]"); if (!host) return;
  const table = document.createElement("table"); table.className = "reports-data-table-grid";
  const head = table.createTHead().insertRow();
  ["Name", ...data.datasets.map((ds) => ds.label)].forEach((name) => { const th = document.createElement("th"); th.scope = "col"; th.textContent = name; head.append(th); });
  const body = table.createTBody();
  data.labels.forEach((label, i) => { const row = body.insertRow(); const th = document.createElement("th"); th.scope = "row"; th.textContent = label; row.append(th); data.datasets.forEach((ds) => { const td = row.insertCell(); td.textContent = ds.data[i] ?? "No data"; }); });
  host.replaceChildren(table);
};

const buildRankedBars = (card, data) => {
  const list = card.querySelector("[data-chart-ranked-list]");
  if (!list) return;
  const dataset = data.datasets[0];
  const rows = data.labels.map((label, index) => ({ label, value: Number(dataset?.data[index]) || 0 }))
    .filter((row) => row.value > 0)
    .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label))
    .slice(0, 5);
  const max = Math.max(1, ...rows.map((row) => row.value));
  const items = rows.map((row) => {
    const item = document.createElement("li"); item.className = "reports-ranked-row";
    const label = document.createElement("span"); label.className = "reports-ranked-label"; label.textContent = row.label;
    const track = document.createElement("progress"); track.className = "reports-ranked-track";
    track.max = max; track.value = row.value; track.setAttribute("aria-label", `${row.value} missed attempts`);
    const value = document.createElement("strong"); value.className = "reports-ranked-value"; value.textContent = String(row.value);
    item.append(label, track, value); return item;
  });
  list.replaceChildren(...items);
};

const showMissingSeries = (card, data) => {
  const note = card.querySelector("[data-chart-series-note]");
  if (!note) return;
  if (!data.has_data) { note.hidden = true; note.textContent = ""; return; }
  const empty = data.datasets.filter((ds) => !ds.data.some((value) => value != null)).map((ds) => ds.label);
  if (card.dataset.chartType === "bar" && data.datasets.length === 1) {
    data.labels.forEach((label, index) => {
      if (data.datasets[0].data[index] == null) empty.push(label);
    });
  }
  note.hidden = !empty.length; note.textContent = empty.length ? `No attempts yet: ${empty.join(", ")}.` : "";
};

const drawSplit = (card, data) => {
  let any = false;
  data.datasets.forEach((dataset) => {
    const canvas = card.querySelector(`[data-split-canvas="${CSS.escape(dataset.label)}"]`);
    const note = card.querySelector(`[data-split-sparse="${CSS.escape(dataset.label)}"]`);
    if (!canvas) return;
    const points = dataset.data.filter((value) => value != null);
    if (points.length < 3) {
      note.hidden = false; note.textContent = points.length ? `Latest: ${points.at(-1)} ${dataset.label === "Points earned" ? "points" : "active learners"}. Not enough activity yet for a trend.` : "No activity yet.";
      canvas.closest("section").classList.add("is-sparse"); return;
    }
    any = true; note.hidden = true; canvas.closest("section").classList.remove("is-sparse");
    const aligned = { labels: data.labels, datasets: [{ ...dataset, data: dataset.data.map((v) => v ?? null) }] };
    new window.Chart(canvas, chartOptions(card, aligned, "line"));
  });
  return true;
};

const loadChart = async (card) => {
  if (!window.Chart) { card.querySelector("[data-chart-error-message]").textContent = "Chart support could not be loaded. Refresh the page to retry."; setState(card, "error"); return; }
  destroyCard(card);
  const controller = new AbortController(); controllers.set(card, controller); setState(card, "loading");
  const form = getReportForm(); const query = form ? new URLSearchParams(new FormData(form)) : new URLSearchParams();
  const learner = document.querySelector("#reports-activity-user"); if (learner?.value) query.set("activity_user", learner.value);
  const granularity = card.querySelector("[data-chart-granularity]"); if (granularity) query.set("granularity", granularity.value);
  const url = new URL(card.dataset.chartUrl, location.origin); query.forEach((v, k) => url.searchParams.set(k, v));
  try {
    const response = await fetch(url, { credentials: "same-origin", headers: { "X-Requested-With": "XMLHttpRequest" }, signal: controller.signal });
    if (!response.ok) throw new Error("Request failed");
    const data = await response.json(); if (!card.isConnected) return;
    payloads.set(card, data); card.querySelector("[data-chart-summary]").textContent = data.summary || "";
    buildTable(card, data); showMissingSeries(card, data);
    const emptyMessage = card.querySelector("[data-chart-empty]");
    if (emptyMessage) emptyMessage.textContent = card.dataset.emptyMessage || "No activity in this period yet.";
    if (!data.has_data || !data.datasets.some((ds) => ds.data.some((v) => v != null))) { setState(card, "empty"); return; }
    if (card.dataset.chartType === "ranked-bars") {
      buildRankedBars(card, data); setState(card, "ready"); return;
    }
    if (card.dataset.chartType === "split-line") { setState(card, "ready"); drawSplit(card, data); return; }
    const dataPoints = data.labels.reduce((count, _, index) => count + (data.datasets.some((ds) => ds.data[index] != null) ? 1 : 0), 0);
    if (card.dataset.chartType === "line" && dataPoints < 3) {
      const values = data.datasets.flatMap((ds) => ds.data.filter((v) => v != null));
      card.querySelector("[data-sparse-value]").textContent = `Latest accuracy: ${values.at(-1)}%`;
      setState(card, "sparse"); return;
    }
    setState(card, "ready");
    const selected = { ...data, datasets: visibleDatasets(data) };
    if (card.dataset.chartType === "horizontal-bar" && card.dataset.yTitle === "Red flag") {
      const count = card.dataset.showAll === "true" ? selected.labels.length : 5;
      selected.labels = selected.labels.slice(0, count); selected.datasets = selected.datasets.map((ds) => ({ ...ds, data: ds.data.slice(0, count) }));
      const toggle = card.querySelector("[data-chart-show-all]"); toggle.hidden = data.labels.length <= 5; toggle.textContent = card.dataset.showAll === "true" ? "Show top 5" : "Show all";
    }
    new window.Chart(card.querySelector("[data-chart-canvas]"), chartOptions(card, selected));
  } catch (error) {
    if (error.name === "AbortError" || !card.isConnected) return;
    card.querySelector("[data-chart-error-message]").textContent = "Chart data could not be loaded. Check your connection and retry."; setState(card, "error");
  }
};

const initialize = (root = document) => root.querySelectorAll("[data-report-chart]").forEach(loadChart);
const collapseMobileFilters = (root = document) => {
  if (window.matchMedia("(max-width: 767px)").matches) {
    root.querySelectorAll(".reports-filter-drawer").forEach((drawer) => { drawer.open = false; });
  }
};
document.body.addEventListener("change", (event) => {
  const form = event.target.closest(".reports-filters"); if (form) { updateCustomRange(form); if (event.target.matches("#id_date_range")) requestAnimationFrame(() => window.htmx?.trigger(form, "change")); return; }
  const granularity = event.target.closest("[data-chart-granularity]"); if (granularity) loadChart(granularity.closest("[data-report-chart]"));
}, true);
document.body.addEventListener("click", (event) => {
  const retry = event.target.closest("[data-chart-retry]"); if (retry) loadChart(retry.closest("[data-report-chart]"));
  const toggle = event.target.closest("[data-chart-show-all]"); if (toggle) { const card = toggle.closest("[data-report-chart]"); card.dataset.showAll = card.dataset.showAll === "true" ? "false" : "true"; loadChart(card); }
  const dismiss = event.target.closest("[data-dismiss-reminder]"); if (dismiss) dismiss.closest("[data-reminder-banner]").remove();
});
document.body.addEventListener("htmx:beforeRequest", (event) => { if (event.detail.elt?.matches(".reports-filters, #reports-activity-user")) document.querySelector("#reports-dashboard-content")?.setAttribute("aria-busy", "true"); });
document.body.addEventListener("htmx:beforeSwap", (event) => {
  if (event.detail.target?.id === "reports-dashboard-content") destroyCharts(event.detail.target);
  if (event.detail.xhr.status === 503 && event.detail.target?.id.startsWith("reminder-status-")) { event.detail.shouldSwap = true; event.detail.isError = false; }
  if (event.detail.elt?.matches(".reports-filters, #reports-activity-user") && event.detail.xhr.status === 400) { event.detail.shouldSwap = true; event.detail.isError = false; }
});
document.body.addEventListener("htmx:afterSwap", (event) => {
  if (event.detail.target?.id === "reports-dashboard-content") { event.detail.target.setAttribute("aria-busy", "false"); const form = getReportForm(); if (form) updateCustomRange(form); }
  initialize(event.detail.target || document);
  collapseMobileFilters(event.detail.target || document);
});
const reportRequestFailed = (event) => {
  if (!event.detail.elt?.matches(".reports-filters, #reports-activity-user")) return;
  const content = document.querySelector("#reports-dashboard-content");
  if (!content) return;
  content.setAttribute("aria-busy", "false");
  let alert = content.querySelector("[data-filter-request-error]");
  if (!alert) { alert = document.createElement("p"); alert.dataset.filterRequestError = ""; alert.className = "reports-filter-error"; alert.setAttribute("role", "alert"); content.prepend(alert); }
  alert.textContent = "Reports could not be updated. Check your connection and change a filter to retry.";
};
document.body.addEventListener("htmx:sendError", reportRequestFailed);
document.body.addEventListener("htmx:responseError", reportRequestFailed);
const initial = getReportForm(); if (initial) { updateCustomRange(initial); initialize(); collapseMobileFilters(); }
