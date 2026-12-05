# Cloud-Native Concurrency Swarm & Race-Condition Hunter — Architecture & Interview Guide

> **One-Sentence Pitch:** An autonomous multi-agent verification and self-healing platform (built with **LangGraph**, **FastMCP**, **Gemini 3.8 Flash**, **Kubernetes**, **PostgreSQL**, **Redis**, and **libcst**) that fires microsecond-synchronized HTTP bursts across distributed microservice pods to organically trigger race conditions, mathematically audits datastore invariants, synthesizes & validates a code patch, rolls out patched containers in Kubernetes, and proves the fix holds under load.

---

## Table of Contents
1. [Problem Statement & Core Insight](#1-problem-statement--core-insight)
2. [High-Level Architecture](#2-high-level-architecture)
3. [End-to-End Execution Flow](#3-end-to-end-execution-flow)
4. [Codebase Deep Dive (Module by Module)](#4-codebase-deep-dive-module-by-module)
   - [4.1 Target Microservice (`target_service/`)](#41-target-microservice-target_service)
   - [4.2 Synchronized Burst Engine (`burst_engine/`)](#42-synchronized-burst-engine-burst_engine)
   - [4.3 Forensic Auditor (`forensic_auditor/`)](#43-forensic-auditor-forensic_auditor)
   - [4.4 Code Patcher (`code_patcher/`)](#44-code-patcher-code_patcher)
   - [4.5 Kubernetes Chaos & Manifests (`chaos_controller/`, `k8s/`)](#45-kubernetes-chaos--manifests-chaos_controller-k8s)
   - [4.6 MCP Tool Servers (`mcp_servers/`)](#46-mcp-tool-servers-mcp_servers)
   - [4.7 LangGraph Swarm & Gemini LLM (`agents/`)](#47-langgraph-swarm--gemini-llm-agents)
   - [4.8 Observability Dashboard (`dashboard/`)](#48-observability-dashboard-dashboard)
5. [Real Production Bugs & Engineering Decisions (Interview Gold)](#5-real-production-bugs--engineering-decisions-interview-gold)
6. [Testing & Verification Strategy](#6-testing--verification-strategy)
7. [Top Interview Questions & Model Answers](#7-top-interview-questions--model-answers)
8. [Operational Command Reference](#8-operational-command-reference)

---

## 1. Problem Statement & Core Insight

### Why Distributed Race Conditions Escape Standard Testing
Single-request unit/integration tests pass 100% of the time on code like:
```python
row = await conn.fetchrow("SELECT balance FROM wallets WHERE user_id = $1", user_id)
if row["balance"] >= amount:
    await conn.execute("UPDATE wallets SET balance = $1 WHERE user_id = $2", row["balance"] - amount, user_id)
```
In production on Kubernetes:
- Multiple pod replicas (`target-service` × 3 pods) run **separate OS processes with independent memory heaps**. An in-memory Python `asyncio.Lock()` inside a pod does **nothing** across pods!
- Because `await conn.fetchrow(...)` yields to the `asyncio` event loop while PostgreSQL processes the query over TCP, **Pod A and Pod B both read `$1,000.00` concurrently**, both pass `balance >= 100`, both write `$900.00` (a **lost update**), and both append a `$100` debit row to `ledger`.
- **Result:** The customer spends `$200+` while only `$100` is subtracted from `wallets.balance` (**TOCTOU — Time-of-Check to Time-of-Use** exploit / double-spend).

### What This Platform Does Differently
1. **Zero Simulation / Zero Mocking:** Everything runs against real **PostgreSQL 16**, real **Redis 7**, and **3 real FastAPI pods in Kubernetes**.
2. **Barrier-Synchronized Exploitation:** Uses `asyncio.Barrier(N)` + non-keepalive HTTP/1.1 connections so all `N` workers hit Kubernetes `kube-proxy` simultaneously and fan out across all 3 pods.
3. **Mathematical Invariant Auditing:** Queries PostgreSQL & Redis directly after the burst to prove whether invariants (`Initial − Debits + Credits == Wallet Balance`, `Inventory == Initial − Reserved`, `Voucher Redemptions <= 1`, `Redis == PostgreSQL`) hold.
4. **LLM + CST Self-Healing Loop:** Feeds only the scoped route file + summarized audit failure + table schema to **Gemini 3.8 Flash**, validates the synthesized Python module (`compile()` + `libcst`), rebuilds the Docker image tagged by SHA-256, executes a real Kubernetes rolling update across all 3 pods, verifies the live code hash via HTTP, resets seed state, and **re-runs the burst to organically prove the fix**.

---

## 2. High-Level Architecture

![High-Level System Architecture](./docs/architecture.svg)

### Repository Map

| Directory | Responsibility | Key Files |
| :--- | :--- | :--- |
| `target_service/` | Vulnerable FastAPI microservice deployed as 3 K8s pods | [`main.py`](target_service/app/main.py), [`db.py`](target_service/app/db.py), [`cache.py`](target_service/app/cache.py), [`routes/wallet.py`](target_service/app/routes/wallet.py), [`routes/inventory.py`](target_service/app/routes/inventory.py), [`routes/voucher.py`](target_service/app/routes/voucher.py), [`Dockerfile`](target_service/Dockerfile) |
| `burst_engine/` | Barrier-synchronized HTTP load generator & nanosecond telemetry | [`executor.py`](burst_engine/executor.py), [`barrier.py`](burst_engine/barrier.py), [`pool.py`](burst_engine/pool.py), [`models.py`](burst_engine/models.py) |
| `forensic_auditor/` | Mathematical invariant engine querying PostgreSQL & Redis directly | [`invariants.py`](forensic_auditor/invariants.py), [`pg_inspector.py`](forensic_auditor/pg_inspector.py), [`redis_inspector.py`](forensic_auditor/redis_inspector.py), [`models.py`](forensic_auditor/models.py) |
| `code_patcher/` | `libcst` static analyzer, deterministic transformers & diff generator | [`analyzer.py`](code_patcher/analyzer.py), [`transforms.py`](code_patcher/transforms.py), [`differ.py`](code_patcher/differ.py) |
| `chaos_controller/` | Kubernetes Python SDK wrappers (`CoreV1Api`, `AppsV1Api`) | [`client.py`](chaos_controller/client.py), [`scaler.py`](chaos_controller/scaler.py), [`restarter.py`](chaos_controller/restarter.py), [`watcher.py`](chaos_controller/watcher.py) |
| `mcp_servers/` | FastMCP domain tool servers composed under `root_mcp` | [`root_server.py`](mcp_servers/root_server.py), [`schema_server.py`](mcp_servers/schema_server.py), [`burst_server.py`](mcp_servers/burst_server.py), [`chaos_server.py`](mcp_servers/chaos_server.py), [`audit_server.py`](mcp_servers/audit_server.py), [`patch_server.py`](mcp_servers/patch_server.py) |
| `agents/` | LangGraph `StateGraph` orchestration & Gemini 3.8 Flash integration | [`graph.py`](agents/graph.py), [`state.py`](agents/state.py), [`llm.py`](agents/llm.py), [`runner.py`](agents/runner.py), `nodes/*.py` |
| `k8s/` | Kubernetes `Deployment`, `Service`, `StatefulSet`, `PDB`, `init.sql` | [`init.sql`](k8s/infra/init.sql), [`postgres-statefulset.yaml`](k8s/infra/postgres-statefulset.yaml), [`redis-statefulset.yaml`](k8s/infra/redis-statefulset.yaml), [`deployment.yaml`](k8s/target/deployment.yaml), [`service.yaml`](k8s/target/service.yaml) |
| `dashboard/` | Streamlit + Plotly UI (Step-by-Step + Autonomous Council + Live Infra) | [`app.py`](dashboard/app.py), [`components/cards.py`](dashboard/components/cards.py), [`components/gantt.py`](dashboard/components/gantt.py), [`components/agent_log.py`](dashboard/components/agent_log.py) |
| `tests/` | Unit tests & live Kubernetes E2E integration test | [`test_burst_engine.py`](tests/test_burst_engine.py), [`test_invariants.py`](tests/test_invariants.py), [`test_patcher.py`](tests/test_patcher.py), [`test_e2e_pipeline.py`](tests/test_e2e_pipeline.py) |

---

## 3. End-to-End Execution Flow

The LangGraph graph ([`agents/graph.py`](agents/graph.py)) uses `Command(goto=..., update=...)` for dynamic routing across 5 nodes sharing [`SwarmState`](agents/state.py):

![End-to-End Execution & Verification Loop](./docs/execution_flow.svg)

1. **Blueprint (`conductor_node`):** Queries live PostgreSQL baseline (`inspect_baseline_state()`) -> calls **Gemini 3.8 Flash** (`ConductorHypothesis`) -> routes to `chaos_controller`.
2. **Pod Verification (`chaos_controller_node`):** Scales/verifies 3 `target-service` pods in Kubernetes -> routes to `burst_engine`.
3. **Exploit Burst (`burst_engine_node`):** Runs `verify_target_health()` -> releases `N` barrier-synchronized HTTP/1.1 (`Connection: close`) requests across all 3 pods -> records `X-Pod-Name`, `X-Trace-ID`, and nanosecond timings -> routes to `forensic_auditor`.
4. **Forensic Audit (`forensic_auditor_node`):** Runs `full_audit()` directly against PostgreSQL & Redis -> detects real lost updates / overdraft / stale cache -> routes to `patcher`.
5. **Gemini Remediation & K8s Rollout (`patcher_node`):** Sends single route file + `libcst` findings + summarized audit failure + table DDL to **Gemini 3.8 Flash** (`RemediationPatch`) -> validates (`compile()` + `libcst.parse_module()`) -> saves `.bak` and writes to disk -> rebuilds `target-service:<sha256[:12]>` -> runs Kubernetes rolling update -> polls `/_meta/code-hashes` -> resets PG/Redis baseline -> loops back to `burst_engine`.
6. **Empirical Verification:** Fires `N` fresh concurrent requests against the 3 Gemini-patched pods -> `forensic_auditor_node` verifies `$0.00` discrepancy & synced cache in PostgreSQL/Redis -> routes to `conductor` (`__end__`).

### `SwarmState` (`agents/state.py`)
`SwarmState` is a `TypedDict` combining:
- **Append-only reducers (`operator.add` / `add_messages`):** `messages`, `agent_log`, `hypotheses`, `invariant_history` (this allows comparing the **pre-patch violated report** and **post-patch verified report** side by side in the UI!).
- **Control & domain fields:** `phase`, `iteration`, `max_iterations`, `target_endpoint`, `target_entity_id`, `concurrency`, `initial_balance`, `initial_quantity`, `require_k8s`, `burst_recipe`, `burst_results`, `chaos_events`, `audit_report`, `patch_diff`, `invariant_holds`.

---

## 4. Codebase Deep Dive (Module by Module)

### 4.1 Target Microservice (`target_service/`)
Built with FastAPI + `asyncpg` + `redis.asyncio`.
- **Zero Mocks ([`db.py`](target_service/app/db.py), [`cache.py`](target_service/app/cache.py)):** Connects strictly to `DATABASE_URL` and `REDIS_URL`; raises `RuntimeError` immediately at startup if unreachable.
- **Pod & Trace Observability ([`middleware.py`](target_service/app/middleware.py)):** `ResponseHeadersMiddleware` generates a UUID `trace_id` per request, measures `X-Request-Start-Us`, and sets `X-Pod-Name` from `settings.POD_NAME` (populated by Kubernetes downward API `metadata.name` in [`deployment.yaml`](k8s/target/deployment.yaml)).
- **Live Code Verification ([`main.py`](target_service/app/main.py)):** Computes SHA-256 hashes (`BOOT_CODE_HASHES`) of `wallet.py`, `inventory.py`, and `voucher.py` at container boot and exposes `GET /_meta/code-hashes` so the patcher can prove live pods actually loaded the new code.

#### The 3 Intentional Concurrency Vulnerabilities
1. **`POST /wallet/debit` ([`routes/wallet.py`](target_service/app/routes/wallet.py)) — TOCTOU Lost-Update + Overdraft + Dual-Write Lag:**
   - Acquires a connection (`async with pool.acquire() as conn:`) in **autocommit mode** (no `conn.transaction()`).
   - Plain `SELECT balance FROM wallets WHERE user_id = $1`, checks `current_balance < amount` in Python, computes `new_balance`, runs `UPDATE wallets SET balance = $1`, appends `'debit'` to `ledger`, and calls `cache_set` on Redis `balance:{user_id}`.
   - Under concurrency, multiple requests pass the check simultaneously, overwrite each other's `UPDATE`, overdraft past `$0.00`, and write stale balances to Redis out of order.
2. **`POST /inventory/reserve` ([`routes/inventory.py`](target_service/app/routes/inventory.py)) — Lost-Update Inventory Oversell:**
   - Plain `SELECT quantity FROM inventory`, Python check `quantity < request_data.quantity`, `UPDATE inventory SET quantity = $1`, inserts into `reservations`, updates Redis `inventory:{item_id}`.
   - Concurrent bursts reserve more items than stock allows while overwriting `inventory.quantity`.
3. **`POST /voucher/redeem` ([`routes/voucher.py`](target_service/app/routes/voucher.py)) — Check-Then-Act + Cache-Aside Bypass:**
   - Checks Redis `voucher:{code}` first, then plain `SELECT value, redeemed FROM vouchers`, then `UPDATE vouchers SET redeemed = true`, credits `wallets`, inserts into `redemptions` and `ledger`, and updates Redis.
   - Concurrent bursts allow a single-use voucher (`WELCOME50`) to be redeemed multiple times across pods.

---

### 4.2 Synchronized Burst Engine (`burst_engine/`)
- **`create_warmed_client` ([`pool.py`](burst_engine/pool.py)):** Configures `httpx.AsyncClient(http2=False, limits=httpx.Limits(max_keepalive_connections=0, max_connections=max(max_connections*2, 100)))`.
- **`burst_worker` ([`barrier.py`](burst_engine/barrier.py)):** Waits at `await barrier.wait()` (`asyncio.Barrier(recipe.concurrency)`). Once the `N`-th coroutine reaches the barrier, all `N` coroutines release in the same event loop tick and send `Connection: close` requests while capturing:
  - `request_sent_ns` (`time.perf_counter_ns()`)
  - `ttfb_ns`
  - `response_complete_ns`
  - `pod_name` (`X-Pod-Name`), `trace_id` (`X-Trace-ID`), `status_code`, `response_body`
- **`execute_burst` & `compute_race_window` ([`executor.py`](burst_engine/executor.py)):**
  - Runs `verify_target_health` first (`GET /health`) — fails immediately if the target service isn't running.
  - Fails loudly on any transport errors (`status_code == 0`) or HTTP `5xx` responses (zero silent fallbacks).
  - Computes `race_window_us = (max_end - min_start) // 1000` and counts overlapping request intervals (`max(s1, s2) < min(e1, e2)`), distinguishing `cross_pod_overlaps` (`pod_1 != pod_2`) from `concurrent_overlaps`.

---

### 4.3 Forensic Auditor (`forensic_auditor/`)
Queries PostgreSQL (`pg_inspector.py`) and Redis (`redis_inspector.py`) directly — **no HTTP response trusting, no random numbers, no hardcoded pass flags**:

1. **`ledger_balance` ([`check_ledger_invariant`](forensic_auditor/invariants.py#L16)):**
   $$\text{raw\_expected} = \text{initial\_balance} - \sum(\text{debits}) + \sum(\text{credits/redeems})$$
   $$\text{expected\_floor} = \max(0.00, \text{raw\_expected})$$
   $$\text{overdraft} = \max(0.00, -\text{raw\_expected})$$
   $$\text{actually\_deducted} = (\text{initial\_balance} + \text{credits}) - \text{current}$$
   $$\text{total\_discrepancy} = \text{current} - \text{raw\_expected} = (\text{current} - \text{expected\_floor}) + \text{overdraft}$$
   - **Invariant passes iff** `current == raw_expected` **and** `current >= 0.00`.
   - **Why clamping `expected_floor >= 0` WITHOUT hiding overdraft matters:** Even if `current` ended up `$0.00` while `$1,500` of debits were approved on a `$1,000` wallet, `raw_expected = -500` so `total_discrepancy = +500` and `passed = False`. The UI displays `Expected Balance (Min $0.00): $0.00` alongside `Approved − Deducted = Free Money` so the math is both legally realistic and crystal clear.
2. **`cache_consistency` ([`check_cache_consistency`](forensic_auditor/invariants.py#L51)):** Asserts Redis `balance:{user_id}` equals PostgreSQL `wallets.balance` (when cached).
3. **`voucher_uniqueness` ([`check_voucher_uniqueness`](forensic_auditor/invariants.py#L70)):** Asserts `SELECT COUNT(*) FROM redemptions WHERE code = $1` is `<= 1`.
4. **`inventory_invariant` ([`check_inventory_invariant`](forensic_auditor/invariants.py#L81)):** Asserts `current_quantity == initial_quantity - SUM(reservations.quantity)` and `current >= 0` (reporting oversold counts if violated).

---

### 4.4 Code Patcher (`code_patcher/`)
Uses **`libcst`** (Concrete Syntax Tree, which preserves comments, formatting, and whitespace unlike stdlib `ast`):
- **`RaceConditionVisitor` ([`analyzer.py`](code_patcher/analyzer.py)):** Tracks per-function AST state (`_has_select`, `_has_update`, `_has_for_update`, `_has_transaction`) and flags unshielded read-modify-write handlers.
- **`ForUpdateTransformer` ([`transforms.py`](code_patcher/transforms.py)):**
  - `leave_SimpleString`: appends `FOR UPDATE` to `SELECT ... FROM ...` SQL strings.
  - `leave_With`: wraps `async with pool.acquire() as conn:` bodies in `async with conn.transaction():` when missing.
- **`AtomicUpdateTransformer` ([`transforms.py`](code_patcher/transforms.py)):** Alternative single-statement atomic `UPDATE ... WHERE balance >= $1 RETURNING balance`.
- **`write_validated_patch` ([`mcp_servers/patch_server.py`](mcp_servers/patch_server.py)):** Compiles (`compile()`), parses (`libcst.parse_module()`), saves a `.bak` backup, writes to disk, and produces a unified diff via [`differ.py`](code_patcher/differ.py).

---

### 4.5 Kubernetes Chaos & Manifests (`chaos_controller/`, `k8s/`)
- **Schema ([`k8s/infra/init.sql`](k8s/infra/init.sql)):** Defines `wallets`, `inventory`, `vouchers`, `ledger`, `reservations`, `redemptions` + seed data (`user-001` = `$1,000.00`, `flash-sale-item-001` = `10`, `WELCOME50` = `$50.00`).
- **Stateful Infrastructure:**
  - `postgres-0` (`postgres:16-alpine` StatefulSet, `1Gi` PVC, `postgres-init-sql` ConfigMap mounted at `/docker-entrypoint-initdb.d`, internal ClusterIP `postgres:5432` + host LoadBalancer `postgres-external` on `127.0.0.1:5433`).
  - `redis-0` (`redis:7-alpine` StatefulSet, `500Mi` PVC, internal `redis:6379` + host LoadBalancer `redis-external` on `127.0.0.1:6379`).
- **Target Deployment (`k8s/target/`):**
  - 3 pod replicas (`target-service`), `livenessProbe` & `readinessProbe` on `GET /health`, downward API injecting `POD_NAME` & `HOSTNAME` (`metadata.name`), `PodDisruptionBudget` (`minAvailable: 1`).
  - `Service` type `LoadBalancer` exposing `127.0.0.1:8080 -> containerPort 8000`.
- **`rolling_restart` ([`chaos_controller/restarter.py`](chaos_controller/restarter.py)):** Patches `spec.template.spec.containers[0].image` (plus `restartedAt` annotation) via Kubernetes `AppsV1Api` and polls until `updated_replicas == ready_replicas == available_replicas == desired` and all old terminating pods are gone.

---

### 4.6 MCP Tool Servers (`mcp_servers/`)
5 FastMCP domain servers mounted into [`root_mcp`](mcp_servers/root_server.py) using `namespace=`:
- `schema`: `parse_openapi_spec`, `identify_mutation_endpoints`, `inspect_database_schema`, `formulate_burst_recipe`
- `burst`: `run_burst`, `analyze_timings`
- `chaos`: `scale_target_deployment`, `restart_target_deployment`, `list_active_pods`
- `audit`: `inspect_baseline_state`, `reset_baseline_state`, `verify_ledger_invariant`, `verify_cache_consistency`, `audit_all_invariants`
- `patch`: `inspect_file_vulnerabilities`, `apply_ast_patch`, `write_validated_patch`, `restore_original_file`, `preview_patch_diff`

---

### 4.7 LangGraph Swarm & Gemini LLM (`agents/`)
- **`get_llm()` ([`agents/llm.py`](agents/llm.py)):** Instantiates `ChatGoogleGenerativeAI(model="gemini-3.8-flash", temperature=0.0)` from `GOOGLE_API_KEY` (fails loudly if missing). `temperature=0.0` ensures deterministic reasoning and code generation.

#### How the LLM Makes Decisions & Exactly What We Send to It
A key architectural rule in this project is **Neuro-Symbolic / Tool-Grounded Separation**:
- **Gemini 3.8 Flash handles semantic reasoning & synthesis** (analyzing schemas/code, formulating race hypotheses, diagnosing root causes from audit numbers, and generating fixed Python code).
- **Deterministic code & tools handle ground-truth execution & gating** (HTTP barriers, SQL/Redis queries, syntax/CST validation, Docker builds, K8s rollouts, and pass/fail checks — the LLM is **never** allowed to declare a test passed!).

There are **two exact LLM calls** in the entire pipeline:

##### LLM Call 1: `conductor_node` — Race Hypothesis Generation ([`agents/nodes/conductor.py`](agents/nodes/conductor.py))
- **Structured Output Schema (`ConductorHypothesis`):**
  Forces Gemini to return strict JSON matching:
  - `risk_level`: `"critical" | "high" | "medium"`
  - `race_mechanism`: e.g. `"TOCTOU Lost-Update"`, `"Dual-Write Cache Lag"`, `"Inventory Check-Then-Act"`
  - `hypothesis_summary`: 2–3 sentence technical explanation of how concurrent pods will break invariants
- **What We Send (~500–800 tokens total):**
  - *System Prompt:* Instructs Gemini to act as the Conductor Agent analyzing an endpoint contract and PostgreSQL schema to formulate a concise race hypothesis.
  - *User Payload:*
    1. `Target Endpoint`: **Only** the matching OpenAPI metadata object for the selected endpoint (from `identify_mutation_endpoints()`, not the whole OpenAPI spec).
    2. `Database Tables`: Column definitions parsed from `k8s/infra/init.sql`.
    3. `Burst Concurrency` & `Target Entity` (e.g., `15 parallel requests on entity 'user-001'`).
    4. `Live Baseline`: Actual queried PostgreSQL balance/quantity before the attack (`wallet_balance=$1000.00, inventory=10`).
- **Decision Produced:** Produces the technical risk classification and hypothesis displayed in **Tab 3 (Autonomous Council Hypotheses)**.

##### LLM Call 2: `patcher_node` — Root Cause Diagnosis & Code Remediation ([`agents/nodes/patcher.py`](agents/nodes/patcher.py))
- **Structured Output Schema (`RemediationPatch`):**
  Forces Gemini to return strict JSON matching:
  - `root_cause`: Technical explanation linking the code lines to the observed DB discrepancy
  - `strategy`: Short strategy name (e.g. `transaction_select_for_update` or `atomic_sql`)
  - `patched_code`: The **complete, runnable Python source code** for the target route module
- **What We Send (~1,200–1,800 tokens total — tightly scoped!):**
  - *System Prompt Rules given to Gemini:*
    1. Return the **complete** valid Python module in `patched_code` (not a partial snippet).
    2. Preserve all imports, `APIRouter` prefix/paths, Pydantic models, `Depends(get_pool)`, `Depends(get_redis)`, `settings.POD_NAME`, `request.state.trace_id`, and all `ledger` / `reservations` / `redemptions` / Redis writes.
    3. Explicitly warns about **`asyncpg` autocommit behavior**: `pool.acquire()` runs in autocommit mode unless wrapped in `async with conn.transaction():`, so `SELECT ... FOR UPDATE` **must** sit inside `conn.transaction()`.
    4. For voucher redemption, warns not to let an unlocked Redis `cache_get` bypass the database row lock.
  - *User Payload (4 compact inputs):*
    1. **Single Target Route Source Code** (`wallet.py`, `inventory.py`, or `voucher.py` — ~55 lines, **never** the whole repository).
    2. **Static CST Findings** from `inspect_file_vulnerabilities()` (`RaceConditionVisitor` hints).
    3. **Summarized Live Audit Failure (`audit_summary`)**: Contains only `financial_discrepancy`, `cache_mismatches`, `race_window_us`, and `failed_invariants` (`name`, `expected`, `actual`, `discrepancy`, `details`). **Deliberately excludes** raw `burst_results["timings"]` (which for 50 workers would waste thousands of tokens).
    4. **PostgreSQL Table Schemas** (`init.sql` table columns).
- **How Gemini Decides the Fix & Validation Guardrails:**
  1. Gemini inspects the SQL statements in the route code alongside the failed invariant (`ledger_balance` discrepancy, `cache_consistency` lag, `voucher_uniqueness > 1`, etc.), diagnoses the exact unprotected window (e.g. plain `SELECT` without `conn.transaction()` / `FOR UPDATE`, or unlocked `cache_get` before DB lock), and synthesizes `patched_code`.
  2. **Guardrail 1 (Syntax & Retry):** Python runs `compile(patch.patched_code, target_file, "exec")`. If a `SyntaxError` occurs, `patcher_node` sends the exact `SyntaxError` back to Gemini for a 1-shot retry.
  3. **Guardrail 2 (Structural & CST Check):** Verifies `"APIRouter"` and `"@router."` still exist, and [`write_validated_patch`](mcp_servers/patch_server.py) parses the code with `libcst.parse_module()` before saving `.bak` and writing to disk.
  4. **Guardrail 3 (Live Empirical Feedback Loop):** Builds `target-service:<sha256[:12]>`, rolls out 3 K8s pods, verifies `/_meta/code-hashes`, resets DB seed data, and re-runs `burst_engine` + `forensic_auditor`. If Gemini's patch fails to eliminate the race in real PostgreSQL/Redis, `forensic_auditor` catches it and routes back to `patcher_node` (up to `max_iterations=3`) with the **new** audit failure so Gemini can refine its patch!

---

### 4.8 Observability Dashboard (`dashboard/`)
- **Two Modes ([`dashboard/app.py`](dashboard/app.py)):**
  1. **Interactive Step-by-Step:** `🔄 Reset DB & Code` -> `1️⃣ Baseline State` -> `2️⃣ Fire Attack Burst 💥` -> `3️⃣ Synthesize Gemini Patch 🛠️` -> `4️⃣ Verify Patched Fix 🟢`.
  2. **1-Click Autonomous Swarm Council:** Executes the full LangGraph pipeline end-to-end.
- **4 Tabs:**
  1. **Invariant Audit & Financial Health:** 3-stage comparison cards ([`cards.py`](dashboard/components/cards.py)) showing Baseline -> Attack Exploit (`Approved − Deducted = Free Money`) -> Gemini Remediated State, plus active sub-invariant expanders.
  2. **Microsecond Interleaving Waterfall:** Plotly Gantt chart ([`gantt.py`](dashboard/components/gantt.py)) colored by real Kubernetes pod name (`X-Pod-Name`), proving cross-pod request overlap.
  3. **Agent Council Reasoning:** Gemini hypotheses, agent log stream, and unified git diff ([`agent_log.py`](dashboard/components/agent_log.py)).
  4. **Live Infrastructure Status:** Real-time TCP/HTTP/API health checks for PostgreSQL, Redis, Target Service, and Kubernetes pods.

---

## 5. Real Production Bugs & Engineering Decisions (Interview Gold)

Mentioning these 6 concrete issues you solved while building and running this live will set you apart in any systems interview:

1. **The `asyncpg` Autocommit + `FOR UPDATE` Trap:**
   - *Symptom:* Adding `SELECT ... FOR UPDATE` alone did NOT fix the race in PostgreSQL.
   - *Root Cause:* In `asyncpg`, `pool.acquire()` defaults to **autocommit mode**. A `SELECT ... FOR UPDATE` outside an explicit `conn.transaction()` acquires the row lock and **immediately releases it** when the `SELECT` finishes — before Python checks `balance < amount` or executes `UPDATE`!
   - *Fix:* Wrapped the entire read-check-update-ledger-cache block inside `async with conn.transaction():` + `SELECT ... FOR UPDATE`.

2. **HTTP/2 Multiplexing Pinning All Traffic to One Kubernetes Pod:**
   - *Symptom:* With `httpx.AsyncClient(http2=True)`, Kubernetes `LoadBalancer` routed 100% of burst requests to a single pod (`pod-1`).
   - *Root Cause:* Kubernetes `kube-proxy` operates at **L4 (per TCP connection)**, not per L7 HTTP/2 stream. HTTP/2 multiplexes all concurrent requests over one warmed TCP socket to one pod.
   - *Fix:* Switched `burst_engine` to `http2=False`, `max_keepalive_connections=0`, and `Connection: close`, forcing `N` distinct TCP connections at barrier release so `kube-proxy` genuinely distributes traffic across all 3 pods.

3. **Docker Desktop `containerd` Ignoring Rebuilt `:latest` Images:**
   - *Symptom:* After rebuilding `target-service:latest` and running `kubectl rollout restart`, new pods still served the old unpatched Python code!
   - *Root Cause:* Docker Desktop's Kubernetes node runs its own `containerd` image store. With `image: target-service:latest` and `imagePullPolicy: IfNotPresent`, `kubelet` saw `:latest` already cached in `containerd` and skipped pulling the newly rebuilt Docker image.
   - *Fix:* Tagged every build with the content hash (`target-service:<sha256[:12]>`) and patched `Deployment.spec.template.spec.containers[0].image`, guaranteeing deterministic cache misses + rollouts, verified by `GET /_meta/code-hashes`.

4. **Windows IPv6 `localhost` Resolution & `asyncpg` Pool Initialization:**
   - *Symptom:* `localhost:5433` timed out in `asyncpg.create_pool(..., timeout=3.0)` while `127.0.0.1:5433` succeeded in `0.15s`.
   - *Root Cause:* `localhost` tried IPv6 `::1` first (Docker Desktop LoadBalancer only bound IPv4), and `asyncpg.create_pool` opens `min_size=10` simultaneous connections by default.
   - *Fix:* Used `127.0.0.1` in `.env` and `min_size=1, max_size=5, timeout=10.0` in audit pool creation, plus exposed K8s Postgres on `5433` to avoid clashing with local Windows PostgreSQL on `5432`.

5. **SQL Comment Syntax Bug in `init.sql`:**
   - *Symptom:* `postgres-0` started empty (`UndefinedTableError: relation "wallets" does not exist`).
   - *Root Cause:* Line 1 of `init.sql` started with `#` (shell/Python comment) instead of `--` (SQL comment), aborting `/docker-entrypoint-initdb.d/init.sql` execution on boot.

6. **Token Efficiency & Safety Guardrails for LLM Code Remediation:**
   - Never dump the whole repo or raw worker timing arrays into Gemini. Scope strictly to the single flagged route file (~55 lines) + table DDL + summarized failed invariants. Validate output with `compile()` + `libcst.parse_module()` + route decorator checks, then verify behavior **organically** via live K8s rollout + real SQL audit.

---

## 6. Testing & Verification Strategy

- **Unit Tests (run offline without K8s/DB):**
  - [`tests/test_burst_engine.py`](tests/test_burst_engine.py): `BurstRecipe` validation & `compute_race_window` cross-pod overlap calculation.
  - [`tests/test_invariants.py`](tests/test_invariants.py): Model aggregation + overdraft edge cases (ensures `expected == "0.00"` never goes negative AND overdraft still fails `passed=False` even when `balance == 0.00`).
  - [`tests/test_patcher.py`](tests/test_patcher.py): `ForUpdateTransformer` SQL rewriting + `conn.transaction()` AST wrapping + `RaceConditionVisitor` detection + unified diff.
  - [`target_service/tests/test_routes.py`](target_service/tests/test_routes.py): FastAPI `ASGITransport` `/health` check & OpenAPI generation.
- **Live End-to-End Integration Test ([`tests/test_e2e_pipeline.py`](tests/test_e2e_pipeline.py)):**
  - Runs `run_swarm_pipeline()` against the **real Kubernetes cluster, real PostgreSQL, real Redis, and real Gemini 3.8 Flash** — verifying end-to-end discovery, exploitation, LLM patching, Docker build, K8s rollout, and post-patch reconciliation (`13/13` tests passing).

---

## 7. Top Interview Questions & Model Answers

### Q1: Why did you need Kubernetes / multiple pods if `asyncpg` in one FastAPI process can already race?
> Even one `uvicorn` async worker can interleave at `await`, **but** a single-process app can accidentally mask bugs with in-process Python locks (`asyncio.Lock`), global variables, or single-process caching (`MockRedis`). Deploying 3 independent pods behind a Kubernetes `LoadBalancer` guarantees separate memory heaps and proves fixes work across distributed nodes (requiring DB row locks or distributed locks, not in-memory mutexes).

### Q2: Why `SELECT ... FOR UPDATE` vs `SERIALIZABLE` isolation vs Atomic `UPDATE ... WHERE balance >= $1`?
> - **`SELECT ... FOR UPDATE` (pessimistic row lock inside `READ COMMITTED` transaction):** Serializes transactions touching the same `user_id` row without failing other users' requests. In PostgreSQL `READ COMMITTED`, waiting transactions automatically re-read the newly committed row version once the lock releases.
> - **Atomic `UPDATE wallets SET balance = balance - $1 WHERE user_id = $2 AND balance >= $1 RETURNING balance`:** Even faster (1 round trip, no lock hold across external calls), though if you also need to read-check-update Redis and write an audit ledger atomically, holding a row lock inside `conn.transaction()` ensures strict ordering across all steps (or you use the Outbox pattern for Redis).
> - **`SERIALIZABLE` isolation:** Prevents anomalies without explicit `FOR UPDATE`, *but* raises `asyncpg.SerializationError` (`40001`), forcing application-level retry loops under contention.

### Q3: How could Redis still go out of sync with PostgreSQL even with `FOR UPDATE`?
> PostgreSQL commits only when exiting `async with conn.transaction():`. If you update Redis **after** exiting the transaction (when the row lock is released), Pod A can commit `900`, Pod B commits `800` and writes `800` to Redis, and then a delayed Pod A overwrites Redis with `900` (**stale cache overwrite**). Updating Redis *inside* the lock reduces the race window, and production systems pair transactions with **Cache-Aside invalidation + TTL** or **CDC / Transactional Outbox** (Debezium -> Kafka -> Redis).

### Q4: Could `SELECT ... FOR UPDATE` cause deadlocks?
> Yes, if two transactions lock **multiple** rows in opposite orders (e.g., transfer from `A -> B` and `B -> A`). Here each request locks a single entity (`user_id` or `item_id` or `code`), which is deadlock-free. For multi-entity transfers, enforce **canonical lock ordering** (`ORDER BY user_id ASC`) or `LOCK` acquisition by sorted primary keys.

### Q5: How do you guarantee the LLM doesn't hallucinate broken code or delete endpoints?
> Three layers of defense:
> 1. **Tight Context + Structured Output:** Only pass the single route file, DDL, and summarized audit failures into `with_structured_output(RemediationPatch)` so tokens stay ~1.5K and context isn't diluted.
> 2. **Static Safety Checks:** Run `compile()`, `libcst.parse_module()`, and verify `APIRouter`/`@router.` decorators exist before writing to disk (with a syntax-error retry loop).
> 3. **Empirical Verification:** Never trust the LLM's claim that it fixed the bug — build the real container, roll it out in K8s, verify `/_meta/code-hashes`, fire a fresh concurrent burst, and let the SQL/Redis Forensic Auditor decide pass/fail.

### Q6: Why did you build FastMCP servers if LangGraph nodes can call Python functions directly?
> Wrapping each capability (`schema`, `burst`, `chaos`, `audit`, `patch`) as a **FastMCP** server (`mcp_servers/root_server.py`) decouples the agent orchestration layer from tool implementation and exposes standardized MCP tool schemas (`stdio` / HTTP) that any MCP-compatible client or multi-agent runner can discover and invoke.

### Q7: What happens during a Kubernetes rolling update (`Patch Agent`) so there's zero downtime?
> Kubernetes `Deployment` creates new ReplicaSet pods with the new `target-service:<sha>` image, waits for their `readinessProbe` (`GET /health` every 2s) to pass before routing `kube-proxy` traffic to them and terminating old pods, constrained by `PodDisruptionBudget` (`minAvailable: 1`). Wait: `setup_lifecycle` in `target_service/app/lifecycle.py` intentionally demonstrates a graceful-shutdown gap (setting `shutting_down = True` without draining in-flight requests).

### Q8: Why do you reset the database (`reset_baseline_state`) before Step 4 verification?
> Because `full_audit` reconciles `wallets.balance` against `initial_balance - SUM(ledger debits)`. If Step 2 left corrupted `ledger` rows in PostgreSQL, Step 4's SQL audit would still see Step 2's historical discrepancy even if 100% of Step 4 requests were perfectly serialized. Saving Step 2's audit report in `SwarmState.invariant_history` preserves the exploit evidence while resetting PostgreSQL/Redis gives Step 4 a clean baseline.

---

## 8. Operational Command Reference

```powershell
# 1. Check Kubernetes cluster & deployed pods/services
kubectl get pods,svc,rs -o wide

# 2. Deploy/re-apply all K8s manifests from scratch
kubectl create configmap postgres-init-sql --from-file=init.sql=k8s/infra/init.sql --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/infra/
kubectl apply -f k8s/target/
kubectl apply -f k8s/chaos/

# 3. Inspect live PostgreSQL tables inside postgres-0 pod
kubectl exec -it postgres-0 -- psql -U swarm -d swarm_db -c "SELECT user_id, balance FROM wallets; SELECT COUNT(*), COALESCE(SUM(amount),0) FROM ledger WHERE type='debit';"

# 4. Run unit tests (fast, no cluster required)
.\.venv\Scripts\pytest.exe tests/test_burst_engine.py tests/test_invariants.py tests/test_patcher.py target_service/tests/test_routes.py -v

# 5. Run ALL tests including live Kubernetes + Gemini 3.8 Flash E2E pipeline
.\.venv\Scripts\pytest.exe -v -s

# 6. Launch Streamlit Dashboard (http://localhost:8501)
.\.venv\Scripts\streamlit.exe run dashboard\app.py
```
