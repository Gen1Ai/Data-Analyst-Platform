"use client";
import * as React from "react";
import { useAuth } from "@/lib/auth";
import { ApiError } from "@/lib/api";

export default function Login({ onDone }: { onDone: () => void }) {
  const { login, register } = useAuth();
  const [mode, setMode] = React.useState<"login" | "register">("login");
  const [email, setEmail] = React.useState("");
  const [password, setPassword] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [err, setErr] = React.useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      if (mode === "login") await login(email, password);
      else await register(email, password);
      onDone();
    } catch (ex: any) {
      setErr(ex instanceof ApiError ? ex.message : String(ex));
    } finally { setBusy(false); }
  };

  return (
    <div className="h-screen flex items-center justify-center bg-panel">
      <form onSubmit={submit} className="w-80 bg-white border border-slate-200 rounded-xl p-6 space-y-4 shadow-sm">
        <div>
          <h1 className="text-lg font-bold">Autonomous Data Analyst</h1>
          <p className="text-xs text-slate-500">Multi-agent AI platform</p>
        </div>
        <label className="block text-xs font-medium text-slate-600">
          Email
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 outline-none" />
        </label>
        <label className="block text-xs font-medium text-slate-600">
          Password
          <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 outline-none" />
        </label>
        {err ? <div className="text-xs text-red-500">{err}</div> : null}
        <button type="submit" disabled={busy}
          className="w-full rounded-lg bg-blue-600 text-white text-sm font-medium py-2 disabled:opacity-50">
          {busy ? "…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button type="button" onClick={() => { setMode(mode === "login" ? "register" : "login"); setErr(""); }}
          className="w-full text-xs text-slate-500 hover:text-blue-600">
          {mode === "login" ? "No account? Register" : "Have an account? Sign in"}
        </button>
      </form>
    </div>
  );
}
