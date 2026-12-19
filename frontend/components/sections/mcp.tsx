"use client";
import * as React from "react";
import { api } from "@/lib/api";

export default function McpSection() {
  const [servers, setServers] = React.useState<any[]>([]);
  const [tools, setTools] = React.useState<any[] | null>(null);
  const [errs, setErrs] = React.useState<any[]>([]);
  const [form, setForm] = React.useState({ name: "", transport: "stdio", command: "", url: "" });

  const refresh = () => api.mcpServers().then(setServers).catch(() => {});
  React.useEffect(() => { refresh(); }, []);

  const add = async () => {
    await api.addMcpServer({ ...form, args: form.command ? [] : undefined });
    setForm({ name: "", transport: "stdio", command: "", url: "" });
    refresh();
  };

  const discover = async () => {
    setTools(null); setErrs([]);
    const r = await api.mcpTools();
    setTools(r.tools); setErrs(r.connection_errors);
  };

  return (
    <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
      <div>
        <h2 className="text-lg font-semibold mb-3">MCP Servers</h2>
        <ul className="space-y-2">
          {servers.map((s) => (
            <li key={s.id} className="flex items-center justify-between border border-slate-200 rounded-lg px-4 py-2.5 bg-white text-sm">
              <div><span className="font-medium">{s.name}</span> <span className="text-xs text-slate-400">{s.transport}{s.url ? ` · ${s.url}` : s.command ? ` · ${s.command}` : ""}</span></div>
              <button onClick={() => api.deleteMcpServer(s.id).then(refresh)} className="text-xs text-slate-400 hover:text-red-500">Remove</button>
            </li>
          ))}
          {servers.length === 0 ? <div className="text-sm text-slate-400">No MCP servers configured.</div> : null}
        </ul>
        <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
          <input placeholder="name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="rounded border border-slate-300 px-3 py-1.5" />
          <select value={form.transport} onChange={(e) => setForm({ ...form, transport: e.target.value })} className="rounded border border-slate-300 px-3 py-1.5 bg-white">
            <option value="stdio">stdio</option><option value="streamable_http">streamable http</option><option value="sse">sse</option>
          </select>
          {form.transport === "stdio" ? <input placeholder="command (e.g. npx)" value={form.command} onChange={(e) => setForm({ ...form, command: e.target.value })} className="rounded border border-slate-300 px-3 py-1.5" /> :
            <input placeholder="url" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} className="rounded border border-slate-300 px-3 py-1.5" />}
          <button onClick={add} className="rounded bg-blue-600 text-white px-4 py-1.5">Add server</button>
        </div>
      </div>
      <div>
        <button onClick={discover} className="text-sm text-blue-600 hover:underline">Discover tools now</button>
        {tools ? (
          <table className="mt-3 w-full text-xs border border-slate-200 rounded-lg overflow-hidden bg-white">
            <thead className="bg-slate-50"><tr><th className="px-3 py-2 text-left">Server</th><th className="px-3 py-2 text-left">Tool</th><th className="px-3 py-2 text-left">Description</th></tr></thead>
            <tbody>{tools.map((t, i) => <tr key={i} className="border-t border-slate-100"><td className="px-3 py-1.5 font-mono">{t.server}</td><td className="px-3 py-1.5 font-mono">{t.name}</td><td className="px-3 py-1.5 text-slate-500">{t.description}</td></tr>)}</tbody>
          </table>
        ) : null}
        {errs.length ? <div className="mt-2 text-xs text-red-500">{errs.map((e) => `${e.server}: ${e.error}`).join(" · ")}</div> : null}
      </div>
    </div>
  );
}
