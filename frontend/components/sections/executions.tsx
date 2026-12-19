"use client";
import * as React from "react";
import { api } from "@/lib/api";

export default function ExecutionsSection() {
  const [rows, setRows] = React.useState<any[]>([]);
  React.useEffect(() => { api.agentExecutions().then(setRows).catch(() => {}); }, []);
  return (
    <div className="max-w-4xl mx-auto px-6 py-8">
      <h2 className="text-lg font-semibold mb-4">Analytics History</h2>
      <table className="w-full text-xs border border-slate-200 rounded-lg overflow-hidden bg-white">
        <thead className="bg-slate-50"><tr>{["Agent", "Status", "Started", "Finished", "Output"].map((h) => <th key={h} className="px-3 py-2 text-left">{h}</th>)}</tr></thead>
        <tbody>
          {rows.slice(0, 40).map((e) => (
            <tr key={e.id} className="border-t border-slate-100">
              <td className="px-3 py-2 font-mono">{e.agent}</td>
              <td className="px-3 py-2"><span className={`rounded-full px-2 py-0.5 text-[10px] ${e.status === "completed" ? "bg-emerald-100 text-emerald-700" : e.status === "failed" ? "bg-red-100 text-red-600" : "bg-slate-100 text-slate-600"}`}>{e.status}</span></td>
              <td className="px-3 py-2 text-slate-400">{new Date(e.started_at).toLocaleString()}</td>
              <td className="px-3 py-2 text-slate-400">{e.finished_at ? new Date(e.finished_at).toLocaleString() : "—"}</td>
              <td className="px-3 py-2 text-slate-500 max-w-[280px] truncate">{e.output_summary}</td>
            </tr>
          ))}
          {rows.length === 0 ? <tr><td colSpan={5} className="px-3 py-4 text-center text-slate-400">No executions yet</td></tr> : null}
        </tbody>
      </table>
    </div>
  );
}
