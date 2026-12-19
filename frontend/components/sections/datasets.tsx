"use client";
import * as React from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function DatasetsSection() {
  const [rows, setRows] = React.useState<any[]>([]);
  const [open, setOpen] = React.useState<any | null>(null);
  const [file, setFile] = React.useState<File | null>(null);
  const [busy, setBusy] = React.useState(false);
  const { user } = useAuth();

  const refresh = () => api.datasets().then(setRows).catch(() => {});
  React.useEffect(() => { refresh(); }, []);

  const upload = async () => {
    if (!file) return;
    setBusy(true);
    try { await api.uploadDataset(file, localStorage.getItem("da_token") || ""); setFile(null); refresh(); }
    catch (e: any) { alert(e.message); } finally { setBusy(false); }
  };

  const openDataset = async (id: number) => {
    const d = await api.dataset(id);
    setOpen(d);
  };

  return (
    <div className="max-w-4xl mx-auto px-6 py-8">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold">Datasets</h2>
        <label className="flex items-center gap-2 text-sm cursor-pointer">
          <input type="file" accept=".csv,.xlsx,.xls,.json,.parquet" onChange={(e) => setFile(e.target.files?.[0] || null)} className="hidden" id="dsfile" />
          <span className={`rounded-lg px-4 py-2 ${file ? "bg-blue-50 text-blue-700" : "bg-blue-600 text-white"}`}>
            {busy ? "Uploading…" : file ? file.name : "Upload dataset"}
          </span>
          {file && !busy ? <button onClick={upload} className="ml-1 text-xs bg-blue-700 text-white rounded px-2 py-1">Go</button> : null}
        </label>
      </div>
      <ul className="space-y-2">
        {rows.map((d) => (
          <li key={d.id} className="flex items-center justify-between border border-slate-200 rounded-lg px-4 py-3 bg-white">
            <div>
              <div className="text-sm font-medium">{d.filename} <span className="text-xs text-slate-400">({d.kind})</span></div>
              <div className="text-xs text-slate-400">{d.num_rows ?? "…"} rows × {d.num_cols ?? "…"} cols</div>
            </div>
            <div className="flex gap-2">
              <button onClick={() => openDataset(d.id)} className="text-xs text-blue-600 hover:underline">Preview</button>
              <button onClick={() => api.deleteDataset(d.id).then(refresh)} className="text-xs text-slate-400 hover:text-red-500">Delete</button>
            </div>
          </li>
        ))}
        {rows.length === 0 ? <div className="text-sm text-slate-400 py-6 text-center">No datasets. Upload a CSV / XLSX / JSON / Parquet.</div> : null}
      </ul>
      {open ? (
        <div className="mt-4 border border-slate-200 rounded-xl p-4 bg-white text-xs overflow-x-auto">
          {open.profile_error ? <div className="text-red-500">{open.profile_error}</div> : (
            <>
              <div className="text-sm font-semibold mb-2">{open.filename}</div>
              <div className="mb-3 grid grid-cols-2 gap-2 text-[11px]">
                {open.profile?.columns?.map((c: any) => (
                  <div key={c.name} className="border border-slate-100 rounded p-1.5">
                    <span className="font-mono">{c.name}</span> <span className="text-slate-400">{c.dtype}</span>
                    <div className="text-slate-500">nulls {c.nulls} · uniq {c.unique}{c.mean != null ? ` · mean ${c.mean}` : ""}</div>
                  </div>
                ))}
              </div>
              {open.quality_report ? <div className="mb-3">Quality: {open.quality_report.duplicate_rows} duplicate rows, {open.quality_report.columns.filter((c: any) => c.nulls > 0).length} columns with nulls</div> : null}
              <table className="w-full border border-slate-200">
                <thead className="bg-slate-50"><tr>{open.profile?.columns?.map((c: any) => <th key={c.name} className="border border-slate-200 px-2 py-1 text-left">{c.name}</th>)}</tr></thead>
                <tbody>{open.preview?.map((r: any, i: number) => <tr key={i}>{open.profile!.columns!.map((c: any) => <td key={c.name} className="border border-slate-200 px-2 py-1">{String(r[c.name] ?? "")}</td>)}</tr>)}</tbody>
              </table>
            </>
          )}
        </div>
      ) : null}
    </div>
  );
}
