# Architecture

## Layer map

```
user (Next.js chat UI)
   │  REST + SSE
   ▼
FastAPI backend
   │  per-user LLM (BYOK, encrypted creds)
   ▼
LangGraph orchestrator
   │  understand → plan → dispatch ⇄ execute_step (parallel Sends) → aggregate
   ▼
16 specialist agents (LangChain tool-calling loops, allowlisted tools)
   │
   ├── sandboxed python (subprocess, HITL approval)
   ├── plotly chart specs
   ├── report writers (html/pdf/xlsx)
   └── MCP tools (user servers, grouped allowlist)
```

## State

One typed `AgentState` (langgraph) carries the whole run: request, plan,
per-step outputs (`operator.add` reducer → parallel-safe), event stream for
the UI, final response. Checkpointed per user in SQLite
(`langgraph.checkpoint.sqlite`), one DB per user id — no cross-user state.

## HITL

`run_python_code` and non-SELECT `sql_query` call `langgraph.interrupt()`.
The run pauses at the checkpointer; `POST /api/chat/approve/{conversation_id}`
resumes with `Command(resume={"approved": bool})`.

## Parallelism

`dispatch` is a conditional router that returns `Send("execute_step", …)` for
every ready step (deps completed, bounded by `MAX_PARALLEL_AGENT_STEPS`),
fan-in via the `step_outputs` reducer. Independent steps run concurrently.
