"use client";
import * as React from "react";
import { useAuth } from "@/lib/auth";

const NAV: { key: string; label: string; icon: string }[] = [
  { key: "chat", label: "New Chat", icon: "💬" },
  { key: "conversations", label: "Conversations", icon: "🕐" },
  { key: "agents", label: "AI Agents", icon: "🤖" },
  { key: "datasets", label: "Datasets", icon: "📊" },
  { key: "reports", label: "Reports", icon: "📄" },
  { key: "executions", label: "Analytics History", icon: "🧪" },
  { key: "mcp", label: "MCP Integrations", icon: "🔌" },
  { key: "providers", label: "AI Provider Settings", icon: "🔑" },
  { key: "profile", label: "Profile & Settings", icon: "👤" },
];

export function Shell({ section, onNavigate, children }: {
  section: string;
  onNavigate: (k: string) => void;
  children: React.ReactNode;
}) {
  const { user, logout } = useAuth();
  return (
    <div className="flex h-screen">
      <aside className="w-[var(--sidebar)] shrink-0 border-r border-slate-200 bg-white flex flex-col">
        <div className="p-4 border-b border-slate-100">
          <div className="text-sm font-bold text-slate-900">Data Analyst</div>
          <div className="text-[11px] text-slate-400">Multi-agent platform</div>
        </div>
        <nav className="flex-1 overflow-y-auto p-2 space-y-0.5">
          {NAV.map((n) => (
            <button key={n.key} onClick={() => onNavigate(n.key)}
              className={`w-full text-left px-3 py-2 rounded-lg text-sm flex items-center gap-2.5 transition-colors
                ${section === n.key ? "bg-blue-50 text-blue-700 font-medium" : "text-slate-600 hover:bg-slate-50"}`}>
              <span className="text-base leading-none">{n.icon}</span>
              <span className="truncate">{n.label}</span>
            </button>
          ))}
        </nav>
        <div className="p-3 border-t border-slate-100">
          <div className="text-xs text-slate-500 truncate">{user?.email}</div>
          <button onClick={logout} className="mt-1 text-xs text-slate-400 hover:text-red-500">Sign out</button>
        </div>
      </aside>
      <main className="flex-1 min-w-0 overflow-y-auto">{children}</main>
    </div>
  );
}
