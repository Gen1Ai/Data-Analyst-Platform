const API = process.env.NEXT_PUBLIC_API ? `${process.env.NEXT_PUBLIC_API}/api` : "/api";

export const TOKEN_KEY = "da_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string | null) {
  if (typeof window === "undefined") return;
  if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
  }
}

async function req(path: string, opts: { method?: string; body?: unknown; auth?: boolean } = {}) {
  const headers: Record<string, string> = {};
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.auth !== false) {
    const t = getToken();
    if (t) headers["Authorization"] = `Bearer ${t}`;
  }
  const res = await fetch(`${API}${path}`, {
    method: opts.method || (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401) { setToken(null); }
  if (!res.ok) {
    let detail = res.statusText;
    try { const j = await res.json(); detail = j.detail || JSON.stringify(j); } catch { /* ignore */ }
    throw new ApiError(res.status, detail);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("application/json") ? res.json() : res.text();
}

export const api = {
  register: (email: string, password: string) => req("/auth/register", { body: { email, password }, auth: false }),
  login: (email: string, password: string) => req("/auth/login", { body: { email, password }, auth: false }),
  me: () => req("/auth/me"),
  logout: () => req("/auth/logout", { method: "POST" }),
  conversations: () => req("/conversations"),
  conversation: (id: number) => req(`/conversations/${id}`),
  deleteConversation: (id: number) => req(`/conversations/${id}`, { method: "DELETE" }),
  chat: (body: { message: string; conversation_id?: number | null; dataset_ids?: number[]; agent_id?: string | null }) =>
    req("/chat", { body }),
  agents: () => req("/agents"),
  agent: (id: string) => req(`/agents/${id}`),
  agentExecutions: () => req("/agents/executions"),
  datasets: () => req("/datasets"),
  dataset: (id: number) => req(`/datasets/${id}`),
  deleteDataset: (id: number) => req(`/datasets/${id}`, { method: "DELETE" }),
  uploadDataset: async (file: File, token: string): Promise<unknown> => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${API}/datasets/upload`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: form });
    if (!res.ok) throw new ApiError(res.status, await res.text());
    return res.json();
  },
  providers: () => req("/providers"),
  connectProvider: (body: { provider: string; api_key: string; model: string; base_url?: string | null; is_default?: boolean }) =>
    req("/providers/connect", { body }),
  testProvider: (body: { provider: string; api_key: string; model: string; base_url?: string | null }) =>
    req("/providers/test", { body }),
  updateProvider: (id: number, body: Record<string, unknown>) =>
    req(`/providers/${id}`, { method: "PATCH", body }),
  deleteProvider: (id: number) => req(`/providers/${id}`, { method: "DELETE" }),
  mcpServers: () => req("/mcp/servers"),
  addMcpServer: (body: Record<string, unknown>) => req("/mcp/servers", { body }),
  deleteMcpServer: (id: number) => req(`/mcp/servers/${id}`, { method: "DELETE" }),
  mcpTools: () => req("/mcp/tools"),
  reports: () => req("/reports"),
  reportUrl: (id: number) => `${API}/reports/${id}/download`,
};

// SSE parse for POST /chat (fetch-based, no EventSource POST support in browsers)
export async function* sseChat(body: { message: string; conversation_id?: number | null; dataset_ids?: number[]; agent_id?: string | null }, signal?: AbortSignal): AsyncGenerator<{ event: string; data: any }> {
  const res = await fetch(`${API}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${getToken()}` },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) {
    let detail = res.statusText;
    try { const j = await res.json(); detail = j.detail || JSON.stringify(j); } catch { /* */ }
    throw new ApiError(res.status, detail);
  }
  const reader = res.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = "message";
      const dataLines: string[] = [];
      for (const line of raw.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7).trim();
        else if (line.startsWith("data: ")) dataLines.push(line.slice(6));
      }
      if (dataLines.length) {
        let data: any = dataLines.join("\n");
        try { data = JSON.parse(data); } catch { /* keep string */ }
        yield { event, data };
      }
    }
  }
}
