"use client";
// Renders a chart spec {chart_type, title, data:[{...}], x, y, series} via plotly.
import * as React from "react";

declare global { interface Window { Plotly: any; } }

type Spec = { chart_type: string; title?: string; data: any[]; x?: string; y?: string; series?: string[] };

function firstNonLabelKey(d: any, x?: string): string {
  const keys = Object.keys(d || {});
  return keys.find((k) => k !== x) || "label";
}

export default function PlotlyChart({ spec }: { spec: Spec }) {
  const ref = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    const draw = () => {
      if (!ref.current || !window.Plotly) return;
      const type = spec.chart_type || "bar";
      const x = spec.x, y = spec.y;
      let traces: any[];
      if (type === "pie") {
        const lk = firstNonLabelKey(spec.data[0], x);
        traces = [{
          type: "pie",
          labels: spec.data.map((d) => d[lk] ?? d.name ?? ""),
          values: spec.data.map((d) => Number(d[y] ?? d.value ?? 0)),
        }];
      } else {
        const series = spec.series?.length ? spec.series : [y];
        traces = series.map((s) => ({
          type: type === "scatter" ? "scatter" : type === "line" ? "scatter" : "bar",
          mode: type === "bar" ? undefined : "lines+markers",
          x: spec.data.map((d) => d[x]),
          y: spec.data.map((d) => Number(d[s])),
          name: String(s),
        }));
      }
      window.Plotly.newPlot(ref.current, traces, {
        margin: { t: 24, r: 16, b: 40, l: 56 },
      }, { displayModeBar: false, responsive: true });
    };
    const loadPlotly = () => new Promise<void>((res, rej) => {
      if (window.Plotly) return res();
      const s = document.createElement("script");
      s.src = "https://cdn.plot.ly/plotly-2.35.2.min.js";
      s.onload = () => res();
      s.onerror = () => rej(new Error("plotly load failed"));
      document.head.appendChild(s);
    });
    let alive = true;
    loadPlotly().then(() => { if (alive) draw(); }).catch(() => {
      if (!alive || !ref.current) return;
      ref.current.innerHTML =
        `<div class="p-3 text-xs text-slate-500">Chart could not render — data preview:</div>` +
        `<div class="overflow-x-auto"><table class="w-full text-xs border border-slate-200">${
          Object.keys(spec.data[0] || {}).length === 0 ? "" :
          `<thead><tr>${Object.keys(spec.data[0]).map((kk) => `<th class="border border-slate-200 p-1 bg-slate-50">${kk}</th>`).join("")}</tr></thead>`
        }<tbody>${spec.data.slice(0, 20).map((r) => `<tr>${Object.values(r).map((v) => `<td class="border border-slate-200 p-1">${String(v) ?? ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    });
    return () => { alive = false; };
  }, [spec]);
  return (
    <div className="my-3 border border-slate-200 rounded-lg bg-white overflow-hidden">
      {spec.title ? <div className="px-3 py-2 text-xs font-semibold text-slate-600 border-b border-slate-100">{spec.title}</div> : null}
      <div ref={ref} style={{ width: "100%", height: 340 }} />
    </div>
  );
}
