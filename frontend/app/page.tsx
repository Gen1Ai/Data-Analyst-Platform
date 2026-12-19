"use client";
import * as React from "react";

export const dynamic = "force-dynamic";

import { Shell } from "@/components/shell";
import Login from "@/components/login";
import { AuthProvider, useAuth } from "@/lib/auth";

export default function Home() {
  return (
    <AuthProvider>
      <Inner />
    </AuthProvider>
  );
}

function Inner() {
  const { user, loading } = useAuth();
  const [section, setSection] = React.useState("chat");
  if (loading) return <div className="flex h-screen items-center justify-center text-slate-400 text-sm">Loading…</div>;
  if (!user) return <Login onDone={() => {}} />;
  return (
    <Shell section={section} onNavigate={setSection}>
      <Page section={section} />
    </Shell>
  );
}

function Page({ section }: { section: string }) {
  switch (section) {
    case "chat": return <ChatSection />;
    case "conversations": return <ConversationsSection />;
    case "agents": return <AgentsSection />;
    case "datasets": return <DatasetsSection />;
    case "reports": return <ReportsSection />;
    case "executions": return <ExecutionsSection />;
    case "mcp": return <McpSection />;
    case "providers": return <ProvidersSection />;
    case "profile": return <ProfileSection />;
    default: return <ChatSection />;
  }
}

import ChatSection from "@/components/sections/chat";
import ConversationsSection from "@/components/sections/conversations";
import AgentsSection from "@/components/sections/agents";
import DatasetsSection from "@/components/sections/datasets";
import ReportsSection from "@/components/sections/reports";
import ExecutionsSection from "@/components/sections/executions";
import McpSection from "@/components/sections/mcp";
import ProvidersSection from "@/components/sections/providers";
import ProfileSection from "@/components/sections/profile";
