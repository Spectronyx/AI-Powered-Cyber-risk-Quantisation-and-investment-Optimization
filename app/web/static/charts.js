"use strict";

/*
 * Tiny SVG chart helpers. The dashboards used to load a 4.5 MB Plotly bundle from a CDN,
 * which dominated page load time. These cover the four charts the app actually needs.
 */

const SVG_NS = "http://www.w3.org/2000/svg";
const W = 640;
const H = 320;
const PAD = { top: 14, right: 18, bottom: 52, left: 78 };
const INK = "#14213d";
const MUTED = "#5d7186";
const LINE = "#dbe4ee";
const ACCENT = "#0b6e75";
const HIGHLIGHT = "#ef6c00";

function el(name, attrs, text) {
  const node = document.createElementNS(SVG_NS, name);
  Object.entries(attrs || {}).forEach(([key, value]) => node.setAttribute(key, String(value)));
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function frame(target, title, xLabel, yLabel) {
  target.innerHTML = "";
  const svg = el("svg", {
    viewBox: `0 0 ${W} ${H}`,
    role: "img",
    "aria-label": title || "chart",
    preserveAspectRatio: "xMidYMid meet",
  });
  svg.appendChild(el("rect", { x: 0, y: 0, width: W, height: H, fill: "white" }));
  if (title) {
    svg.appendChild(el("text", { x: W / 2, y: 22, "text-anchor": "middle", fill: INK, "font-size": 13, "font-weight": 600 }, title));
  }
  const left = PAD.left;
  const right = W - PAD.right;
  const top = PAD.top + (title ? 16 : 0);
  const bottom = H - PAD.bottom;
  if (xLabel) {
    svg.appendChild(el("text", { x: (left + right) / 2, y: H - 8, "text-anchor": "middle", fill: MUTED, "font-size": 11 }, xLabel));
  }
  if (yLabel) {
    const label = el("text", { x: 12, y: (top + bottom) / 2, fill: MUTED, "font-size": 11, transform: `rotate(-90 12 ${(top + bottom) / 2})`, "text-anchor": "middle" }, yLabel);
    svg.appendChild(label);
  }
  target.appendChild(svg);
  return { svg, left, right, top, bottom };
}

function empty(target, message) {
  target.innerHTML = "";
  const p = document.createElement("span");
  p.className = "muted";
  p.textContent = message;
  target.appendChild(p);
}

function scale(value, low, high, from, to) {
  if (high === low) return (from + to) / 2;
  return from + ((value - low) / (high - low)) * (to - from);
}

function axes(ctx, low, high, ticks, formatY) {
  const { svg, left, right, top, bottom } = ctx;
  for (let i = 0; i <= ticks; i += 1) {
    const value = low + ((high - low) * i) / ticks;
    const y = scale(value, low, high, bottom, top);
    svg.appendChild(el("line", { x1: left, x2: right, y1: y, y2: y, stroke: LINE }));
    svg.appendChild(
      el("text", { x: left - 8, y: y + 4, "text-anchor": "end", fill: MUTED, "font-size": 10 }, formatY(value))
    );
  }
  svg.appendChild(el("line", { x1: left, x2: right, y1: bottom, y2: bottom, stroke: MUTED }));
  svg.appendChild(el("line", { x1: left, x2: left, y1: top, y2: bottom, stroke: MUTED }));
}

function xLabels(ctx, labels, formatX) {
  const { svg, left, right, bottom } = ctx;
  const step = (right - left) / Math.max(labels.length - 1, 1);
  const every = Math.max(1, Math.ceil(labels.length / 8));
  labels.forEach((label, index) => {
    if (index % every !== 0 && index !== labels.length - 1) return;
    const x = labels.length === 1 ? (left + right) / 2 : left + step * index;
    svg.appendChild(
      el("text", { x, y: bottom + 18, "text-anchor": "middle", fill: MUTED, "font-size": 10 }, formatX(label))
    );
  });
}

function chartLine(targetId, points, options) {
  const target = document.getElementById(targetId);
  if (!target) return;
  const opts = options || {};
  if (!points || points.length === 0) {
    empty(target, opts.emptyMessage || "No data to plot.");
    return;
  }
  const formatY = opts.formatY || ((v) => String(Math.round(v * 100) / 100));
  const formatX = opts.formatX || ((v) => String(v));
  const ctx = frame(target, opts.title, opts.xLabel, opts.yLabel);
  const values = points.map((p) => Number(p.y) || 0);
  const low = Math.min(0, ...values);
  const high = Math.max(...values, low + 1e-9);
  axes(ctx, low, high, 4, formatY);

  const span = Math.max(points.length - 1, 1);
  const coords = points.map((p, i) => ({
    x: points.length === 1 ? (ctx.left + ctx.right) / 2 : ctx.left + ((ctx.right - ctx.left) * i) / span,
    y: scale(Number(p.y) || 0, low, high, ctx.bottom, ctx.top),
  }));
  const path = coords.map((c, i) => `${i === 0 ? "M" : "L"}${c.x.toFixed(2)},${c.y.toFixed(2)}`).join(" ");
  ctx.svg.appendChild(el("path", { d: path, fill: "none", stroke: ACCENT, "stroke-width": 2 }));
  coords.forEach((c, i) => {
    const isKnee = opts.highlightIndex === i;
    const dot = el("circle", {
      cx: c.x,
      cy: c.y,
      r: isKnee ? 6 : 3.5,
      fill: isKnee ? HIGHLIGHT : ACCENT,
      stroke: "white",
      "stroke-width": 1,
    });
    const tip = el("title", {}, `${formatX(points[i].x)}: ${formatY(Number(points[i].y) || 0)}`);
    dot.appendChild(tip);
    ctx.svg.appendChild(dot);
  });
  xLabels(ctx, points.map((p) => p.x), formatX);
}

function chartBar(targetId, labels, values, options) {
  const target = document.getElementById(targetId);
  if (!target) return;
  const opts = options || {};
  if (!labels || labels.length === 0) {
    empty(target, opts.emptyMessage || "No data to plot.");
    return;
  }
  const formatY = opts.formatY || ((v) => String(Math.round(v * 100) / 100));
  const ctx = frame(target, opts.title, opts.xLabel, opts.yLabel);
  const numbers = values.map((v) => Number(v) || 0);
  const low = Math.min(0, ...numbers);
  const high = Math.max(...numbers, low + 1e-9);
  axes(ctx, low, high, 4, formatY);

  const slot = (ctx.right - ctx.left) / labels.length;
  const barWidth = Math.max(6, slot * 0.68);
  numbers.forEach((value, i) => {
    const zeroY = scale(0, low, high, ctx.bottom, ctx.top);
    const valueY = scale(value, low, high, ctx.bottom, ctx.top);
    const x = ctx.left + slot * i + (slot - barWidth) / 2;
    const y = Math.min(zeroY, valueY);
    const rect = el("rect", {
      x,
      y,
      width: barWidth,
      height: Math.max(1, Math.abs(zeroY - valueY)),
      fill: ACCENT,
      rx: 2,
    });
    rect.appendChild(el("title", {}, `${labels[i]}: ${formatY(value)}`));
    ctx.svg.appendChild(rect);
  });

  const step = Math.max(1, Math.ceil(labels.length / 8));
  labels.forEach((label, i) => {
    if (i % step !== 0 && i !== labels.length - 1) return;
    const x = ctx.left + slot * i + slot / 2;
    ctx.svg.appendChild(
      el("text", { x, y: ctx.bottom + 18, "text-anchor": "middle", fill: MUTED, "font-size": 10 }, String(label))
    );
  });
}
