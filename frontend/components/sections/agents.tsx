"use client";
import * as React from "react";
import { api } from "@/lib/api";

export default function AgentsSection() {
  const [agents, setAgents] = React.useState<any[]>([]);
  const [open, setOpen] = React.useState<any | null>(null);
  const [task, setTask] = React.useState("");
  const [running, setRunning] = React.useState(false);
  const [result, setResult] = React.useState("");
  const [exes, setExes] = React.useState<any[]>([]);

  React.useEffect(() => {
    api.agents().then(setAgents).catch(() => {});
    api.agentExecutions().then(setExes).catch(() => {});
  }, []);

  const run = async (agentId: string) => {
    if (!task.trim() || running) return;
    setRunning(true); setResult("");
    try {
      // direct execute returns SSE; read the final event
      const res = await fetch(`/api/agents/${agentId}/execute`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${localStorage.getItem("da_token")}` },
        body: JSON.stringify({ task }),
      });
      const text = await res.text();
      const m = text.match(/event: final\ndata: (.*?)(?:\n\n|$)/s);
      if (m) setResult(JSON.parse(m[1]).response);
      else setResult(text);
    } catch (e: any) { setResult(`Error: ${e.message}`); }
    finally { setRunning(false); api.agentExecutions().then(setExes).catch(() => {}); }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8">
      <h2 className="text-lg font-semibold mb-4">AI Agents</h2>
      <div className="grid grid-cols-2 gap-3">
        {agents.map((a) => (
          <button key={a.id} onClick={() => setOpen(open?.id === a.id ? null : a)}
            className={`text-left border rounded-xl p-4 bg-white hover:shadow-sm transition ${open?.id === a.id ? "border-blue-400 ring-1 ring-blue-200" : "border-slate-200"}`}>
            <div className="font-medium text-sm">{a.name}</div>
            <div className="text-xs text-slate-500 mt-1 line-clamp-2">{a.description}</div>
          </button>
        ))}
      </div>
      {open ? (
        <div className="mt-4 border border-slate-200 rounded-xl p-4 bg-white space-y-3">
          <div className="text-sm font-semibold">{open.name} <span className="text-xs font-normal text-slate-400">({open.id})</span></div>
          <div className="text-xs text-slate-500">Tools: {open.tool_groups.join(", ")} · Triggers on: {open.routing_hints.join(", ")}</div>
          <textarea value={task} onChange={(e) => setTask(e.target.value)} rows={2}
            placeholder="Task for this agent, e.g. 'Segment customers by RFM'"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
          <button onClick={() => run(open.id)} disabled={running}
            className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm disabled:opacity-40">
            {running ? "Running…" : "Run"}
          </button>
          {result ? <pre className="text-xs bg-slate-50 border border-slate-200 rounded-lg p-3 max-h-72 overflow-auto whitespace-pre-wrap">{result}</pre> : null}
        </div>
      ) : null}
      <h3 className="text-sm font-semibold mt-8 mb-3">Recent executions</h3>
      <table className="w-full text-xs border border-slate-200 rounded-lg overflow-hidden">
        <thead className="bg-slate-50"><tr>{["Agent", "Status", "Started", "Summary"].map((h) => <th key={h} className="px-3 py-2 text-left">{h}</th>)}</tr></thead>
        <tbody>
          {exes.slice(0, 20).map((e) => (
            <tr key={e.id} className="border-t border-slate-100">
              <td className="px-3 py-2 font-mono">{e.agent}</td>
              <td className="px-3 py-2"><span className={`rounded-full px-2 py-0.5 text-[10px] ${e.status === "completed" ? "bg-emerald-100 text-emerald-700" : e.status === "failed" ? "bg-red-100 text-red-600" : "bg-slate-100 text-slate-600"}`}>{e.status}</span></td>
              <td className="px-3 py-2 text-slate-400">{new Date(e.started_at).toLocaleString()}</td>
              <td className="px-3 py-2 text-slate-500 truncate max-w-[200px]">{e.output_summary}</td>
            </tr>
          ))}
          {exes.length === 0 ? <tr><td colSpan={4} className="px-3 py-4 text-center text-slate-400">No executions yet</td></tr> : null}
        </tbody>
      </table>
    </div>
  );
}
