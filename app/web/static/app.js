"use strict";

const DIST_KEYS = ["mean", "p10", "p50", "p90", "p95", "p99"];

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
    chartLine("lec-chart", lec.map((point) => ({ x: point.loss_inr, y: point.exceedance_probability })), {
      title: "Loss exceedance curve",
      xLabel: "Loss (INR)",
      yLabel: "Probability",
      formatY: (v) => `${Math.round(v * 100)}%`,
      formatX: (v) => formatINR(v),
    });
    const units = Object.entries(data.by_unit || {});
    chartBar("unit-chart", units.map(([name]) => name), units.map(([, summary]) => summary.mean), {
      title: "Expected annual loss by unit",
      yLabel: "INR",
      formatY: formatINR,
    });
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
    const frontier = await apiGet(`/api/optimize/frontier?max_budget_inr=${budget}&points=5&${simulationParams()}`);
    chartLine("frontier-chart", frontier.points.map((point) => ({
      x: point.budget_inr,
      y: point.portfolio.residual_ale_summary.mean,
    })), {
      title: "Residual ALE vs budget (orange = knee)",
      xLabel: "Budget (INR)",
      yLabel: "Mean residual ALE (INR)",
      highlightIndex: frontier.points.findIndex((point) => point.is_knee),
      formatY: formatINR,
      formatX: formatINR,
    });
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
    const coverageData = await apiGet(`/api/frameworks/coverage?actions=${encodeURIComponent(actions)}`);
    const rows = coverageData.coverage || [];
    chartBar("framework-chart", rows.map((row) => row.framework), rows.map((row) => row.coverage_ratio), {
      title: "Covered framework controls",
      yLabel: "Coverage ratio",
      formatY: (v) => `${Math.round(v * 100)}%`,
    });
    const gaps = rows.flatMap((row) => row.controls.filter((control) => control.status === "gap").map((control) => `${row.framework}: ${control.id}`));
    document.getElementById("gap-list").textContent = gaps.length ? gaps.join(" · ") : "No gaps for the selected portfolio.";
  } catch (error) {
    document.getElementById("framework-chart").textContent = error.message;
  }
}
