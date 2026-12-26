# Northstar — AI Serving Platform

A small, runnable reference implementation for model serving operations and durable agent workflows. It includes an operator console, a Python service, a streaming runtime adapter, bounded priority scheduling, request event streams, and checkpointed workflows with an approval gate.

## Demo and design

- [Hosted Northstar (Render)](https://ai-model-serving-and-workflow-platform.onrender.com) — configured deployment of the reference service; Render reports the latest deployment failed as of December 26, 2026. This is the configured URL, not a verified live release. Operator access is required when configured.
- [Northstar control plane design (Figma)](https://www.figma.com/design/71fjezgjcMQM8LFsD9nEKT?node-id=1-2) — editable design concept, not live telemetry.

On the redesign branch, run the server as described below and open the console. Use **Operator access** to enter the configured bearer token (if applicable); it remains in tab memory only. The console hides unverified counts until it receives authenticated data.

The redesigned console reads the existing HTTP API; it does not hard-code the Figma snapshot or expose provider credentials. In demo mode, the runtime remains deterministic, not model inference. A hosted instance must use an operator token and a properly configured bind address; the free tier does not guarantee durable SQLite storage across restarts/redeploys.

### Verify the console locally

```sh
python3 -m unittest discover -s tests -v
node --check static/app.js
node --test scripts/test_console.cjs
```

Optional end-to-end browser smoke test (requires Python Playwright and a working Chromium binary):

```sh
CHROMIUM_PATH=/path/to/chromium python3 scripts/verify_console.py --screenshot /tmp/northstar.png
```

The browser script uses an isolated loopback service and temporary SQLite database. It requires no hosted credentials. The dependency-free Node tests cover render state and authentication denial; they do not replace browser layout or interaction testing.

Review result (Dec 26, 2026): upstream Python tests and dependency-free Node tests passed; the optional browser check could not start because the Chromium executable was absent in the review environment. No production deployment or public-access changes were made.

## Developer profiles

- [GitHub](https://github.com/Shawdaimarie)
- [Handshake](https://app.joinhandshake.com/profiles/tk8y6b)
- [Codeforces](https://codeforces.com/profile/Shawdaimarie)
- [LeetCode](https://leetcode.com/u/Shawdaimarie/)
- [CodeChef](https://www.codechef.com/users/plush_rain_95)

## Run locally

Requires Python 3.10 or newer. The service uses only the Python standard library.

```bash
python3 server.py
```

Run the command from the project directory.

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). The default `demo` backend emits a clearly identified deterministic response so the console can be explored without model weights. It does not run a language model and does not report token usage.

To connect a local OpenAI-compatible server such as a vLLM deployment:

```bash
MODEL_BACKEND=vllm \
MODEL_NAME=your-immutable-model-alias \
MODEL_REVISION=sha256-or-release-id \
OPENAI_BASE_URL=http://127.0.0.1:8000/v1 \
python3 server.py
```

The endpoint must support `POST /chat/completions`, streamed `data:` events, and `stream_options.include_usage` to report exact output token rates. `MODEL_NAME` is passed to that server. `MODEL_REVISION` is captured in each request and workflow snapshot; the remote backend must map the alias to an immutable model artifact. This service records the revision but cannot verify a remote artifact digest.

Set `HOST` (defaults to loopback `127.0.0.1`), `PORT`, `PLATFORM_DB`, `MAX_ACTIVE_REQUESTS`, `MAX_QUEUED_REQUESTS`, and `MAX_TENANT_ACTIVE` to adjust local settings. The SQLite database is created at `data/platform.sqlite3` by default.

## What is implemented

- **Inference lifecycle:** JSON validation, tenant and priority fields, queue and tenant limits, deadlines, cancellation, a bounded dispatcher, request snapshots, and separate control and generated-text event types.
- **Runtime seam:** a small `Runtime.generate` contract with a deterministic demo implementation and a streaming OpenAI-compatible HTTP adapter. The connected inference server owns token-level continuous batching, prompt chunking, GPU placement, precision, quantization, and KV cache policy.
- **Workflow graph:** a versioned draft → deterministic validation → refinement cycle → human approval → permission-checked save tool → terminal graph. The maximum step count prevents runaway cycles.
- **Durability:** SQLite WAL transactions checkpoint each completed workflow step and its outputs before advancing. On restart, running workflows resume at the next committed node. An idempotency key `(run_id, step_id)` protects the sample tool effect from duplicate execution.
- **Governance:** workflow inputs are typed and bounded, the graph is fixed and versioned, deterministic validation runs separately from model output, tools must be registered with a matching permission, and the sample write tool is behind approval.
- **Operator console:** deployments, model/runtime configuration, active requests, workflow runs, approvals, and health. Failures include a reason and a resume or resubmit action where available.

## API sketch

```bash
curl -s http://127.0.0.1:8080/api/health

curl -s -X POST http://127.0.0.1:8080/api/inference \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Summarize the design trade-offs.","tenant":"team-a","priority":1,"max_tokens":128}'

curl -N http://127.0.0.1:8080/api/requests/REQUEST_ID/events

curl -s -X POST http://127.0.0.1:8080/api/workflows/start \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"Draft a concise release note for the new model endpoint."}'
```

Useful read routes: `/api/overview`, `/api/deployments`, `/api/models`, `/api/requests`, `/api/workflows`, `/api/workflows/{id}`, `/api/approvals`, `/api/health`, and `/api/events`. Approvals use `POST /api/approvals/{id}/approve` or `/reject`; a failed workflow can resume with `POST /api/workflows/{id}/resume`.

The dependency-free synchronous Python client in `client.py` wraps inference submission, streamed structured events, workflow runs, and approval decisions:

```python
from client import PlatformClient

client = PlatformClient()
request = client.submit_inference("Explain continuous batching in one paragraph.")
for event in client.stream_events(request["id"]):
    if event.kind == "token":
        print(event.data.get("text", ""), end="", flush=True)
    else:
        print(f"\n[{event.kind}] {event.data}")
```

## Architecture

```mermaid
flowchart LR
  UI[Operator console] --> API[Python HTTP API]
  API --> Q[Priority and quota dispatcher]
  Q --> R[Runtime adapter]
  R --> B[OpenAI-compatible model server]
  API --> DB[(SQLite WAL)]
  API --> W[Workflow runner]
  W --> DB
  W --> R
  W --> P[Deterministic policy functions]
  W --> A[Human approval]
  W --> T[Allowlisted tool registry]
  API --> S[SSE request events]
```

The platform dispatcher bounds active requests, honors priority and per-tenant active quotas, and applies queue backpressure. The reference adapter sends requests to one serving API; iteration-level continuous batching and prompt/generation scheduling must be provided by that backend. The service does not claim to implement a block-level KV cache manager. GPU, KV block, fragmentation, and prefix-sharing metrics are reported as unavailable until a metrics adapter is connected.

## Scope and production follow-up

This is a single-process reference, not a production deployment. It is intended to make the contracts and operator flows concrete. Before exposing it to users, replace the local transport and storage with authenticated service boundaries, a shared transactional database and durable queue, secrets management, audit retention, and health/metrics adapters. Add adapter-specific cancellation that can interrupt backend work. Use an immutable model registry to resolve and verify revisions. For a first production inference runtime, configure a serving engine with continuous batching and its own prompt chunking and KV block manager; attach its measured Prometheus or native telemetry.

Current measured values are local queue depth, active slots, queue time, workflow status, and backend-reported output token throughput when `include_usage` is supported. The console does not fabricate GPU utilization, accelerator memory, KV allocation, fragmentation, or historical time-series data. The HTTP service has no authentication and should remain bound to a trusted local environment until an authenticated gateway and authorization checks are added.

## Local review — November 2026

The default loopback demo remains local-only. Set PLATFORM_API_TOKEN (at least 32 characters) to protect all API routes with an operator bearer token; non-loopback binding refuses to start without it. This is one trusted operator boundary, not per-tenant identity authorization. Use a production gateway with TLS and scoped identities before shared use. Request bodies require one nonnegative Content-Length of at most 1,000,000 bytes; incomplete reads time out.
