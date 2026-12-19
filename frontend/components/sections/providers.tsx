"use client";
import * as React from "react";
import { api } from "@/lib/api";

const MODELS: Record<string, string[]> = {
  anthropic: ["claude-opus-4-5", "claude-sonnet-4-5", "claude-haiku-4-5"],
  openai: ["gpt-5", "gpt-5-mini", "o4-mini"],
  google: ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.5-flash-lite"],
  openai_compatible: [],
};

export default function ProvidersSection() {
  const [rows, setRows] = React.useState<any[]>([]);
  const [form, setForm] = React.useState({ provider: "anthropic", api_key: "", model: "claude-haiku-4-5", base_url: "", is_default: true });
  const [msg, setMsg] = React.useState("");
  const [testing, setTesting] = React.useState(false);

  const refresh = () => api.providers().then(setRows).catch(() => {});
  React.useEffect(() => { refresh(); }, []);

  const pickProvider = (p: string) => setForm({ ...form, provider: p, model: (MODELS[p] || [""])[0] });

  const test = async () => {
    setTesting(true); setMsg("");
    try { const r = await api.testProvider({ ...form }); setMsg(`✓ ${r.message}`); }
    catch (e: any) { setMsg(`✗ ${e.message}`); }
    finally { setTesting(false); }
  };

  const save = async () => {
    setMsg("");
    try { await api.connectProvider({ ...form, base_url: form.base_url || null }); setMsg("Saved."); setForm({ ...form, api_key: "" }); refresh(); }
    catch (e: any) { setMsg(e.message); }
  };

  return (
    <div className="max-w-3xl mx-auto px-6 py-8 space-y-6">
      <div>
        <h2 className="text-lg font-semibold mb-2">Your AI Providers</h2>
        <p className="text-xs text-slate-500 mb-4">Bring your own API keys. Keys are encrypted at rest and never shown again after saving.</p>
        <ul className="space-y-2 mb-6">
          {rows.map((r) => (
            <li key={r.id} className="flex items-center justify-between border border-slate-200 rounded-lg px-4 py-2.5 bg-white text-sm">
              <div>{r.provider} <span className="text-slate-400 text-xs">· {r.model}{r.base_url ? " · " + r.base_url : ""}{r.is_default ? " · default" : ""}</span></div>
              <button onClick={() => api.deleteProvider(r.id).then(refresh)} className="text-xs text-slate-400 hover:text-red-500">Delete</button>
            </li>
          ))}
          {rows.length === 0 ? <div className="text-sm text-slate-400">No providers yet — add one below to run analyses.</div> : null}
        </ul>

        <div className="border border-slate-200 rounded-xl p-4 bg-white space-y-3">
          <div className="grid grid-cols-2 gap-3 text-sm">
            <label className="block"><span className="text-xs text-slate-500">Provider</span>
              <select value={form.provider} onChange={(e) => pickProvider(e.target.value)} className="mt-1 w-full rounded border border-slate-300 px-3 py-2 bg-white">
                <option value="anthropic">Anthropic Claude</option>
                <option value="openai">OpenAI</option>
                <option value="google">Google Gemini</option>
                <option value="openai_compatible">OpenAI-compatible endpoint</option>
              </select></label>
            <label className="block"><span className="text-xs text-slate-500">Model</span>
              <input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })}
                list={MODELS[form.provider]?.length ? "modelopts" : undefined}
                className="mt-1 w-full rounded border border-slate-300 px-3 py-2" />
              {MODELS[form.provider]?.length ? <datalist id="modelopts">{MODELS[form.provider].map((m) => <option key={m} value={m} />)}</datalist> : null}</label>
            <label className="block col-span-2"><span className="text-xs text-slate-500">API key</span>
              <input type="password" value={form.api_key} onChange={(e) => setForm({ ...form, api_key: e.target.value })} placeholder="sk-…" className="mt-1 w-full rounded border border-slate-300 px-3 py-2" /></label>
            <label className="block col-span-2"><span className="text-xs text-slate-500">Base URL (optional)</span>
              <input value={form.base_url} onChange={(e) => setForm({ ...form, base_url: e.target.value })} placeholder="https://…" className="mt-1 w-full rounded border border-slate-300 px-3 py-2" /></label>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600"><input type="checkbox" checked={form.is_default} onChange={(e) => setForm({ ...form, is_default: e.target.checked })} /> Set as default provider</label>
          {msg ? <div className={`text-xs ${msg.startsWith("✗") ? "text-red-500" : "text-emerald-600"}`}>{msg}</div> : null}
          <div className="flex gap-2">
            <button onClick={test} disabled={testing || !form.api_key} className="rounded-lg border border-slate-300 px-4 py-2 text-sm disabled:opacity-40">{testing ? "Testing…" : "Test connection"}</button>
            <button onClick={save} disabled={!form.api_key && rows.length > 0} className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm disabled:opacity-40">Save configuration</button>
          </div>
        </div>
      </div>
    </div>
  );
}
