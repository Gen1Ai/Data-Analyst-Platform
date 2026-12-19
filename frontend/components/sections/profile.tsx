"use client";
import * as React from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function ProfileSection() {
  const { user, logout } = useAuth();
  const [limits, setLimits] = React.useState<any>(null);
  React.useEffect(() => { api.me().then((u) => setLimits(u)).catch(() => {}); }, []);
  return (
    <div className="max-w-2xl mx-auto px-6 py-8">
      <h2 className="text-lg font-semibold mb-4">Profile</h2>
      <div className="border border-slate-200 rounded-xl p-5 bg-white space-y-2 text-sm">
        <div className="text-xs text-slate-400">Email</div>
        <div>{user?.email}</div>
        <div className="text-xs text-slate-400 pt-2">Member since</div>
        <div>{limits?.created_at ? new Date(limits.created_at).toLocaleDateString() : "—"}</div>
      </div>
      <button onClick={logout} className="mt-4 text-xs text-slate-400 hover:text-red-500">Sign out</button>
    </div>
  );
}
