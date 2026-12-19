"use client";
import * as React from "react";
import { api, getToken } from "@/lib/api";

export default function ReportsSection() {
  const [rows, setRows] = React.useState<any[]>([]);
  React.useEffect(() => { api.reports().then(setRows).catch(() => {}); }, []);
  return (
    <div className="max-w-3xl mx-auto px-6 py-8">
      <h2 className="text-lg font-semibold mb-4">Generated Reports</h2>
      {rows.length === 0 ? <div className="text-sm text-slate-400">No reports yet. Reports appear here after an analysis run produces one.</div> : (
        <ul className="space-y-2">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center justify-between border border-slate-200 rounded-lg px-4 py-3 bg-white">
              <div className="text-sm">{r.title} <span className="text-xs text-slate-400 uppercase">{r.format}</span></div>
              <a href={api.reportUrl(r.id)} className="text-xs text-blue-600 hover:underline">Download</a>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
