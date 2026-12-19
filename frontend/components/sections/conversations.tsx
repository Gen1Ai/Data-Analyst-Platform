"use client";
import * as React from "react";
import { api } from "@/lib/api";

export default function ConversationsSection() {
  const [rows, setRows] = React.useState<any[]>([]);
  React.useEffect(() => { api.conversations().then(setRows).catch(() => {}); }, []);
  return (
    <div className="max-w-3xl mx-auto px-6 py-8">
      <h2 className="text-lg font-semibold mb-4">Conversations</h2>
      {rows.length === 0 ? <div className="text-sm text-slate-400">No conversations yet.</div> : (
        <ul className="space-y-2">
          {rows.map((c) => (
            <li key={c.id} className="flex items-center justify-between border border-slate-200 rounded-lg px-4 py-3 bg-white">
              <div>
                <div className="text-sm font-medium">{c.title}</div>
                <div className="text-xs text-slate-400">{new Date(c.created_at).toLocaleString()}</div>
              </div>
              <button onClick={() => api.deleteConversation(c.id).then(() => setRows((r) => r.filter((x) => x.id !== c.id)))}
                className="text-xs text-slate-400 hover:text-red-500">Delete</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
