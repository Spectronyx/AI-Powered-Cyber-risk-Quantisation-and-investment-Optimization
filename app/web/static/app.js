"use strict";

const DIST_KEYS = ["mean", "p10", "p50", "p90", "p95", "p99"];
const PLOT_LAYOUT = { margin: { t: 30, r: 20, b: 50, l: 70 }, paper_bgcolor: "white", plot_bgcolor: "white" };
const PLOT_CONFIG = { responsive: true, displaylogo: false };

function formatINR(amount) {
  const sign = amount < 0 ? "-" : "";
  const value = Math.abs(Number(amount) || 0);
  const trim = (text) => text.replace(/\.?0+$/, "");
  if (value >= 10000000) return `${sign}₹${trim((value / 10000000).toFixed(2))} Cr`;
  if (value >= 100000) return `${sign}₹${trim((value / 100000).toFixed(2))} L`;
  if (value >= 1000) return `${sign}₹${trim((value / 1000).toFixed(2))} K`;
  if (value === 0) return "₹0";
  return `${sign}₹${trim(value.toFixed(2))}`;
}

async function apiGet(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

function renderCards(element, summary, label) {
  if (!element || !summary) return;
  element.innerHTML = DIST_KEYS.map((key) => `
    <div class="card">
      <span class="label">${label} ${key}</span>
      <span class="value">${formatINR(summary[key])}</span>
    </div>`).join("");
}

function simulationParams() {
  const config = window.RISKOPT || { seed: 42, n_trials: 1000 };
  return `n_trials=${config.n_trials}&seed=${config.seed}`;
}

function setupLive() {
  if (window.RISKOPT_LIVE) return;
  window.RISKOPT_LIVE = true;
  const status = document.getElementById("live-status");
  if (!status || typeof EventSource === "undefined") return;
  const stream = new EventSource("/api/events/risk");
  stream.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data);
      status.textContent = `Latest snapshot ${payload.run_id}: mean ${formatINR(payload.org_ale_summary.mean)}`;
    } catch (error) {
      status.textContent = "Received an unreadable snapshot event.";
    }
  };
  stream.onerror = () => { status.textContent = "Live stream unavailable; refresh to reload."; };
}

async function renderExecutive() {
  try {
    const data = await apiGet(`/api/risk/summary?${simulationParams()}`);
    renderCards(document.getElementById("executive-summary"), data.org_ale_summary, "ALE");
    const lec = data.lec_points || [];
    Plotly.newPlot("lec-chart", [{
      x: lec.map((point) => point.loss_inr),
      y: lec.map((point) => point.exceedance_probability),
      mode: "lines",
      name: "exceedance",
    }], { ...PLOT_LAYOUT, title: "Loss exceedance curve", xaxis: { title: "Loss (INR)" }, yaxis: { title: "Probability" } }, PLOT_CONFIG);
    const units = Object.entries(data.by_unit || {});
    Plotly.newPlot("unit-chart", [{
      x: units.map(([name]) => name),
      y: units.map(([, summary]) => summary.mean),
      type: "bar",
      name: "mean",
    }], { ...PLOT_LAYOUT, title: "Expected annual loss by unit", yaxis: { title: "INR" } }, PLOT_CONFIG);
    setupLive();
  } catch (error) {
    document.getElementById("executive-summary").textContent = error.message;
  }
}

async function renderOptimizer() {
  const budgetInput = document.getElementById("budget");
  const budget = Number(budgetInput ? budgetInput.value : 10000000) || 0;
  const base = `/api/optimize/recommendation?budget_inr=${budget}&${simulationParams()}`;
  try {
    const data = await apiGet(base);
    const actions = document.getElementById("selected-actions");
    if (actions) actions.textContent = data.selected_actions.length ? data.selected_actions.join(", ") : "No actions selected at this budget.";
    renderCards(document.getElementById("optimizer-summary"), data.portfolio.residual_ale_summary, "Residual");
    const frontier = await apiGet(`/api/optimize/frontier?max_budget_inr=${budget}&points=8&${simulationParams()}`);
    Plotly.newPlot("frontier-chart", [{
      x: frontier.points.map((point) => point.budget_inr),
      y: frontier.points.map((point) => point.portfolio.residual_ale_summary.mean),
      mode: "lines+markers",
      name: "residual ALE",
      marker: { color: frontier.points.map((point) => point.is_knee ? "#ef6c00" : "#0b6e75"), size: frontier.points.map((point) => point.is_knee ? 14 : 8) },
    }], { ...PLOT_LAYOUT, title: "Residual ALE vs budget (orange = knee)", xaxis: { title: "Budget (INR)" }, yaxis: { title: "Mean residual ALE (INR)" } }, PLOT_CONFIG);
  } catch (error) {
    document.getElementById("optimizer-summary").textContent = error.message;
  }
}

async function runWhatIf(event) {
  event.preventDefault();
  const value = (id) => (document.getElementById(id)?.value || "").trim();
  const transform = { name: "dashboard" };
  const assetId = value("asset-id");
  if (assetId) transform.criticality_delta = { [assetId]: Number(document.getElementById("criticality-delta").value) };
  const findingId = value("finding-id");
  const status = value("finding-status");
  if (findingId && status) transform.finding_status = { [findingId]: status };
  const scenarioId = value("scenario-id");
  if (scenarioId) transform.tef_multiplier = { [scenarioId]: Number(document.getElementById("tef-multiplier").value) };
  const payload = {
    ...transform,
    n_trials: window.RISKOPT.n_trials,
    seed: window.RISKOPT.seed,
    budget_inr: Number(value("budget")) || 0,
    input_provenance: "synthetic",
  };
  try {
    const response = await fetch("/api/scenarios/what-if", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error((await response.json()).detail || "scenario failed");
    const data = await response.json();
    renderCards(document.getElementById("baseline-summary"), data.baseline_ale_summary, "Baseline");
    renderCards(document.getElementById("scenario-summary"), data.scenario_ale_summary, "Edited");
    renderCards(document.getElementById("delta-summary"), data.delta_ale_summary, "Delta");
    document.getElementById("whatif-actions").textContent = `Recommended: ${data.recommended_actions.join(", ") || "none"}`;
  } catch (error) {
    document.getElementById("delta-summary").textContent = error.message;
  }
}

async function renderFrameworks() {
  const actionText = document.getElementById("actions")?.value || "";
  const actions = actionText.split(",").map((item) => item.trim()).filter(Boolean).join(",");
  try {
    const maps = await apiGet("/api/frameworks/maps");
    const coverageData = await apiGet(`/api/frameworks/coverage?actions=${encodeURIComponent(actions)}`);
    const rows = coverageData.coverage || [];
    Plotly.newPlot("framework-chart", [{
      x: rows.map((row) => row.framework),
      y: rows.map((row) => row.coverage_ratio),
      type: "bar",
      name: "covered",
    }], { ...PLOT_LAYOUT, title: "Covered framework controls", yaxis: { title: "Coverage ratio", range: [0, 1] } }, PLOT_CONFIG);
    const gaps = rows.flatMap((row) => row.controls.filter((control) => control.status === "gap").map((control) => `${row.framework}: ${control.id}`));
    document.getElementById("gap-list").textContent = gaps.length ? gaps.join(" · ") : "No gaps for the selected portfolio.";
    void maps;
  } catch (error) {
    document.getElementById("framework-chart").textContent = error.message;
  }
}
