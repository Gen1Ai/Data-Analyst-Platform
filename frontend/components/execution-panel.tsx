"use client";
import * as React from "react";

export type ExecEvent = { type: string; agent: string; message: string; plan?: unknown };

const AGENT_NAMES: Record<string, string> = {
  manager: "Manager",
  data_analyst: "Data Analyst",
  data_cleaning: "Data Cleaning",
  sql_database: "SQL Database",
  data_visualization: "Visualization",
  business_intelligence: "Business Intelligence",
  predictive_analytics: "Predictive Analytics",
  anomaly_detection: "Anomaly Detection",
  report_generator: "Report Generator",
  customer_analytics: "Customer Analytics",
  marketing_analytics: "Marketing Analytics",
  root_cause: "Root Cause Analysis",
  decision_intelligence: "Decision Intelligence",
  financial_analyst: "Financial Analyst",
  competitor_intelligence: "Competitor Intelligence",
  data_storyteller: "Data Storyteller",
  quality_assurance: "Quality Assurance",
};

export function nameOf(agent: string) { return AGENT_NAMES[agent] || agent; }

export default function ExecutionPanel({ events, active }: { events: ExecEvent[]; active: boolean }) {
  if (!events.length) return null;
  const visible = events.filter((e) => !["ping"].includes(e.type)).slice(-40);
  return (
    <div className="border border-slate-200 rounded-lg bg-white overflow-hidden text-xs my-2">
      <div className="px-3 py-2 font-semibold text-slate-700 border-b border-slate-100 flex items-center gap-2">
        {active ? <span className="w-2 h-2 rounded-full bg-blue-500 exec-pulse" /> : <span className="w-2 h-2 rounded-full bg-emerald-500" />}
        Execution activity
      </div>
      <div className="max-h-56 overflow-y-auto divide-y divide-slate-50">
        {visible.map((e, i) => (
          <div key={i} className="px-3 py-1.5 flex gap-2">
            <span className="font-mono text-[11px] text-slate-400 w-36 shrink-0 truncate">{nameOf(e.agent)}</span>
            <span className="text-slate-600 truncate">{e.message}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
