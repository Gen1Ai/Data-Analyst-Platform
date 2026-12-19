"use client";
import * as React from "react";
import { api, sseChat, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import Markdown from "@/components/markdown";
import PlotlyChart from "@/components/plotly";
import ExecutionPanel, { ExecEvent } from "@/components/execution-panel";

type Msg = { id: number; role: string; content: string; agent?: string | null; created_at?: string };
type Approval = { task: string; value: any } | null;

export default function ChatSection() {
  const { user } = useAuth();
  const [convoId, setConvoId] = React.useState<number | null>(null);
  const [messages, setMessages] = React.useState<Msg[]>([]);
  const [input, setInput] = React.useState("");
  const [agent, setAgent] = React.useState<string>("");
  const [agents, setAgents] = React.useState<any[]>([]);
  const [datasets, setDatasets] = React.useState<any[]>([]);
  const [selectedDatasets, setSelectedDatasets] = React.useState<number[]>([]);
  const [streaming, setStreaming] = React.useState(false);
  const [events, setEvents] = React.useState<ExecEvent[]>([]);
  const [approval, setApproval] = React.useState<Approval>(null);
  const [err, setErr] = React.useState("");
  const abortRef = React.useRef<AbortController | null>(null);

  React.useEffect(() => {
    api.agents().then(setAgents).catch(() => {});
    api.datasets().then(setDatasets).catch(() => {});
  }, []);

  const send = async (text: string) => {
    if (!text.trim() || streaming) return;
    setInput("");
    setErr("");
    const userMsg = { id: Date.now(), role: "user", content: text };
    setMessages((m) => [...m, userMsg]);
    const streamId = Date.now() + 1;
    setMessages((m) => [...m, { id: streamId, role: "assistant", content: "", agent: "manager" }]);
    setEvents([]);
    setApproval(null);
    setStreaming(true);
    abortRef.current = new AbortController();
    try {
      for await (const { event, data } of sseChat(
        { message: text, conversation_id: convoId, dataset_ids: selectedDatasets, agent_id: agent || null },
        abortRef.current.signal)) {
        if (event === "event") {
          setEvents((ev) => [...ev, data as ExecEvent]);
        } else if (event === "interrupt") {
          if (data.conversation_id) setConvoId(data.conversation_id);
          setApproval({ task: "manager", value: data });
        } else if (event === "final") {
          setMessages((m) => m.map((x) => x.id === streamId
            ? { ...x, content: data.response || "", agent: data.agent || "manager" } : x));
          if (data.conversation_id) setConvoId(data.conversation_id);
        } else if (event === "error") {
          setErr(data.error || "Execution failed");
          setMessages((m) => m.map((x) => x.id === streamId ? { ...x, content: `**Error:** ${data.error}` } : x));
        }
      }
    } catch (ex: any) {
      if (ex?.name !== "AbortError") setErr(ex instanceof ApiError ? ex.message : String(ex));
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const stop = () => abortRef.current?.abort();

  const approve = async (approved: boolean) => {
    if (!approval || convoId === null) return;
    setApproval(null);
    setErr("");
    setStreaming(true);
    try {
      const res = await fetch(`/api/chat/approve/${convoId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${localStorage.getItem("da_token")}` },
        body: JSON.stringify({ approved, note: "" }),
      });
      const j = await res.json();
      if (j.still_paused) { setApproval({ task: "manager", value: j }); setStreaming(false); return; }
      setMessages((m) => [...m, { id: Date.now(), role: "assistant", content: j.final_response || "Execution resumed.", agent: "manager" }]);
    } catch (ex: any) { setErr(String(ex)); }
    finally { setStreaming(false); }
  };

  return (
    <div className="max-w-3xl mx-auto px-4 py-6">
      <div className="h-[calc(100vh-200px)] overflow-y-auto pr-2 space-y-4">
        {messages.length === 0 ? (
          <div className="text-center py-16 text-slate-400">
            <div className="text-4xl mb-3">📈</div>
            <div className="text-sm">Ask anything about your data.</div>
            <div className="text-xs mt-1 text-slate-400">
              e.g. “Analyze my marketing campaign performance” — attach a dataset, the Manager routes the experts for you.
            </div>
          </div>
        ) : messages.map((m) => (
          <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div className={`max-w-[85%] rounded-xl px-4 py-3 text-sm ${m.role === "user" ? "bg-blue-600 text-white" : "bg-white border border-slate-200"}`}>
              {m.role === "assistant" && m.agent ? <div className="text-[10px] uppercase tracking-wide text-slate-400 mb-1">{m.agent} agent</div> : null}
              {m.role === "user" ? <div className="whitespace-pre-wrap">{m.content}</div> : <Markdown text={m.content} />}
            </div>
          </div>
        ))}
      </div>

      <div className="fixed bottom-0 left-[var(--sidebar)] right-0 bg-white border-t border-slate-200 px-4 py-3">
        <div className="max-w-3xl mx-auto">
          <ExecutionPanel events={events} active={streaming} />
          {approval ? (
            <div className="mb-2 border border-amber-300 bg-amber-50 rounded-lg p-3 text-xs">
              <div className="font-semibold text-amber-800 mb-1">Approval required</div>
              <pre className="text-[11px] text-slate-600 bg-white rounded p-2 overflow-x-auto max-h-40">{JSON.stringify(approval.value?.interrupts || approval.value, null, 2).slice(0, 800)}</pre>
              <div className="mt-2 flex gap-2">
                <button onClick={() => approve(true)} className="rounded bg-emerald-600 text-white px-3 py-1.5">Approve & continue</button>
                <button onClick={() => approve(false)} className="rounded border border-slate-300 px-3 py-1.5">Reject</button>
              </div>
            </div>
          ) : null}
          {err ? <div className="text-xs text-red-500 mb-2">{err}</div> : null}
          <div className="flex items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input); } }}
              placeholder="Analyze my marketing campaign performance…"
              rows={2}
              className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm resize-none focus:border-blue-500 outline-none"
            />
            <button onClick={() => send(input)} disabled={streaming || !input.trim()}
              className="rounded-lg bg-blue-600 text-white px-4 py-2 text-sm font-medium disabled:opacity-40">Send</button>
            {streaming ? <button onClick={stop} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">Stop</button> : null}
          </div>
          <div className="mt-2 flex items-center gap-2 text-xs text-slate-500 flex-wrap">
            <select value={agent} onChange={(e) => setAgent(e.target.value)} className="rounded border border-slate-300 px-2 py-1 text-xs bg-white">
              <option value="">Manager (auto-route)</option>
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
            <div className="flex items-center gap-1 flex-wrap">
              <span>Attach:</span>
              {datasets.length === 0 ? <span className="text-slate-400">no datasets</span> :
                datasets.map((d) => (
                  <button key={d.id}
                    onClick={() => setSelectedDatasets((s) => s.includes(d.id) ? s.filter((x) => x !== d.id) : [...s, d.id])}
                    className={`rounded-full px-2.5 py-0.5 border text-[11px] ${selectedDatasets.includes(d.id) ? "bg-blue-50 border-blue-300 text-blue-700" : "border-slate-300 text-slate-500"}`}>
                    {d.filename}
                  </button>
                ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
