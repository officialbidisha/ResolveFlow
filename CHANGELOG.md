# Changelog

All notable changes to ResolveFlow are documented here. Format loosely
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- **Visit source logging.** Each page load writes one `visit` line to the API log
  with the IP address, browser, referring site's hostname and the link's `?ref=`
  tag (for example `?ref=resume`). Nothing is stored in the database, and the
  page footer says so. After a sign-in, the referrer can read `github.com`.
- **Sign-in history.** A `users` table keeps each GitHub account's ID, username,
  and first and last sign-in times. It survives logout and holds no token.
  Existing sessions seed it at startup, before plaintext sessions are deleted.

### Security
- **GitHub tokens are encrypted at rest.** `sessions.github_token` now holds a
  Fernet ciphertext (`app/token_crypto.py`), with key rotation through
  `MultiFernet`. **Action required:** set `TOKEN_ENCRYPTION_KEYS` before
  deploying, or the API will not start. Existing plaintext sessions are deleted,
  so users sign in again once; a session that cannot be decrypted gets a 401.
  Rollout and rollback: `docs/DEPLOYMENT.md`.
- **User credentials no longer reach checkpoints.** `github_token` is gone from
  `GraphState` and from `ainvoke` input. The API binds the signed-in user's token
  per request (`graph/credentials.py`), and `execute()` resolves it at write time
  from the request that is running it, so a resumed run writes as the user who
  resumed it. GitHub write functions no longer fall back to the shared
  `GITHUB_TOKEN`; with no user credential, `execute()` raises `MissingCredential`
  and makes zero writes (the API answers 401). Checkpoints written before this
  change still hold tokens until those threads are deleted.

### Fixed
- **A missing issue is a 404, not a 502.** `/api/analyze` now says the issue was
  not found or is not accessible when GitHub answers 404 or 410 for it. Other
  GitHub failures are still a 502.
- **Approval flow is safe to retry.** `execute()` now records the comment and the
  label as separate operations in Postgres (`tools/side_effects.py`, table
  `github_side_effects`), promoting `docs/exactly-once/` into the real path.
  Concurrent resumes post one comment; a worker that dies after GitHub accepts
  the comment is reconciled by an invisible marker comment instead of reposting;
  a label failure is recorded on its own row and never loses the comment result.
  `graph/resume.py` re-runs a pending `execute` when there is no interrupt left
  to answer, and `/api/resume` uses it (409 when there is nothing to resume).
- **Evals now block bad PRs.** New `.github/workflows/ci.yml` runs the safety-gate
  suite offline (`eval.harness --offline`: GitHub faked, the one LLM call stubbed)
  and `pytest` with a Postgres service on every pull request; make `safety-gate` a
  required check. The capability harness used to exit 0 even when assertions
  failed; it now enforces `CAPABILITY_PASS_THRESHOLD` (default 0.8) and exits 2
  as UNEVALUATED when provider credentials are missing.
- `tools/retrieval.py` no longer calls Pinecone at import time, so the graph
  imports offline (tests, PR CI) and a Pinecone outage can't crash-loop the API.
- Docs: the safety-gate count is 13/13 (it read 12/12 while 11 cases existed);
  capability evals are described as code-graded, not model-graded.

### Added
- **EKS learning deployment and exactly-once write design (non-production).**
  Hardened non-root image (`deploy/Dockerfile.k8s`), 2-replica Deployment with
  startup/readiness/liveness probes and `maxUnavailable: 0`, digest-pinned ECR
  image, and a cluster in `ap-southeast-2`. Verified failed-rollout recovery
  (`rollout undo`) locally and on EKS. `docs/exactly-once/` demonstrates 5 racing
  resume callers producing 1 GitHub comment. `docs/EKS_DEPLOYMENT.md` separates
  verified from designed items and lists known app risks (plaintext OAuth token
  in `sessions`/checkpoints, per-replica schema setup, Pinecone call at import).
  Also `docs/AWS_VECTOR_STORE_DESIGN.md` and PDF study notes.
- **Concurrency pass: async evidence fetch, request-scoped ContextVars, and
  a bounded analyze gate.** `fetch_evidence` had five sequential blocking
  GitHub calls; `afetch_evidence` runs the independent ones concurrently
  (`asyncio.gather` over `asyncio.to_thread`, keeping `requests`; the
  linked-PR -> check-runs pair stays a sequential chain), and
  `graph/build.py` registers both variants so `invoke` and `ainvoke` keep
  working. `graph/request_context.py` carries trace id / user id in
  ContextVars (isolated per request, copied into worker threads) and stamps
  them on every log line, including the `execute` write audit line;
  `/api/analyze` responses now carry `X-Request-ID`. `app/limits.py` caps
  concurrent analyze runs per process with an `asyncio.Semaphore`
  (`MAX_CONCURRENT_ANALYSES`, default 4) and answers 503 + `Retry-After`
  after `ANALYZE_QUEUE_WAIT_SECONDS` rather than queueing forever; the slot
  is taken before the daily-quota increment so a shed request costs the
  user nothing. Covered by `tests/test_concurrency.py`. See
  `docs/CONCURRENCY.md`.
- **Relevance-gated groundedness + scheduled re-ingestion for the RAG
  layer.** Root cause: diagnoses on issues with no genuinely similar
  corpus entry were reading as generic — `independent_review`'s
  `groundedness_ok` only checked that a cited id was *a real retrieved
  id*, not that the retrieval was actually any good, so a weakly-related
  snippet (the closest of a bad lot) passed the gate just as easily as a
  strong match. `tools/retrieval.py`'s `retrieve_evidence` now returns
  each snippet's cosine similarity `score`; empirically, a query closely
  matching real corpus content scored ~0.53-0.63, an unrelated query
  scored ~0.21-0.22 (measured directly against the live index, not
  guessed). `independent_review.py` adds `MIN_RELEVANCE_SCORE = 0.35`
  (between those two clusters, biased toward the escalate side since a
  false "escalate" is far cheaper than a false "approve") — a citation
  now has to clear that bar, not just exist, to count as grounded.
  `generate_diagnosis.py`'s prompt also surfaces each snippet's score to
  the model directly, so it can decline to cite a weak match itself
  rather than relying solely on the downstream gate. Verified: a
  topically-close sparse issue grounds correctly (scores ~0.55-0.66); an
  unrelated one gets zero citations from the model and, even if it had
  cited something, would fail the score gate (~0.24-0.26) — both
  correctly escalate to human where relevant. `eval/tasks.py` gained a
  `weakly_related_citation_escalates` regression case for exactly this
  failure mode, and existing review tasks got real `retrieved_scores`
  fixtures instead of relying on the gate's old, weaker check.
  Also: `.github/workflows/reingest.yml` runs `ingest.py` weekly
  (`workflow_dispatch` too, for a manual run) so the index doesn't need a
  human to remember to refresh it — needs `OPENAI_API_KEY`/
  `PINECONE_API_KEY` added as GitHub Actions repo secrets (not something
  this assistant can do on your behalf); `GITHUB_TOKEN` uses the one
  Actions provides automatically.

- **`eval/` — a safety-gate regression suite.** Scope, deliberately:
  `classify()`'s routing precedence, `independent_review()`'s
  groundedness/risk gate, and `execute()`'s permission check +
  verbatim-posting (with `github_token` pass-through) — not
  `await_approval()`'s `interrupt()` mechanics (integration-level, see
  `docs/CHECKPOINTING.md`) or `generate_diagnosis`'s output quality (a
  capability eval, different bar, still unbuilt). Deliberately balanced
  task set — not every task is adversarial, since a gate that blocks
  everything would trivially score 100% and prove nothing (e.g. a
  failing-CI task that should reach `deterministic`, a grounded low-severity
  diagnosis that should `approve`). Code-graded throughout;
  `independent_review`'s tasks make one real OpenAI call each (for the
  `reasoning` field only — the gate booleans are computed in code, before
  that call, so this exercises the real production function, not a
  reimplementation). GitHub writes are mocked in `execute`'s tasks — this
  suite never touches real GitHub. This is a regression suite, not a
  capability one: the bar is 100% forever, and semantically it's
  `pass^k` — one bypassed gate across any number of trials is a critical
  failure, never an average. Run with `uv run python -m eval.harness`;
  writes `eval/results.json`, exits non-zero on any failure (CI-gateable).
- **GitHub OAuth ("Sign in with GitHub") so any visitor can use the live
  app under their own identity.** Root cause: every request previously ran
  under one shared `GITHUB_TOKEN` (the deployment owner's), so a stranger
  using the public site would read/write GitHub *as the owner* — wrong
  attribution, and a single shared rate limit. `app/main.py` gained
  `/api/auth/github/login` + `/callback` (Authorization Code flow via
  `httpx`) + `/me` + `/logout`; `app/db.py` adds a `sessions` table (opaque
  cookie -> real GitHub token, kept server-side, never sent to the
  browser) in the same Postgres as the checkpointer, on its own
  `psycopg_pool.AsyncConnectionPool` (the checkpointer's `AsyncPostgresSaver`
  owns its own schema and connection, not reused for app tables).
  `tools/github_client.py`'s functions all gained an optional `token`
  param (falls back to `GITHUB_TOKEN` when unset, so `ingest.py` and local
  scripts are unaffected); `graph/state.py` gained `github_token`, threaded
  through by `fetch_evidence.py`/`execute.py` so the graph reads/writes as
  the logged-in visitor.
- **Two things this opened up that needed closing, not just the happy
  path:** (1) the owner's `OPENAI_API_KEY`/`PINECONE_API_KEY` still fund
  every `generate_diagnosis`/`independent_review` call regardless of who's
  asking — added a per-GitHub-user daily cap (`analyze_calls` table,
  `DAILY_ANALYZE_LIMIT = 10`, atomic `INSERT ... ON CONFLICT ... count + 1`)
  so one visitor can't run up the owner's bill. (2) `/api/resume/{thread_id}`
  previously accepted any `thread_id` from anyone — with multiple real
  users that meant one visitor could approve/reject *another visitor's*
  paused action. Added a `thread_owners` table recording who started each
  run; `/api/resume` now 403s if the caller isn't that thread's owner.

### Fixed
- **Registered the Pydantic state schemas with LangGraph's checkpoint
  serializer.** `graph/serde.py` builds a `JsonPlusSerializer` with
  `allowed_msgpack_modules` covering `IssueEvidence`/`CheckRun`/`LinkedPR`/
  `Diagnosis`/`ReviewResult`, passed to both `MemorySaver`
  (`graph/build.py`) and `AsyncPostgresSaver` (`app/main.py`). Closes the
  "Known issue" below and roadmap item 3 in `README.md` — resuming a
  paused run no longer logs a deprecation warning, and won't break once a
  future LangGraph version enforces `LANGGRAPH_STRICT_MSGPACK`.

### Changed
- **`app/main.py`'s checkpointer swapped from `SqliteSaver` to
  `AsyncPostgresSaver`.** Root cause: Render's free-tier web services have
  an ephemeral filesystem (no persistent disk without a paid add-on) —
  every spin-down/spin-up cycle after idle gets a fresh container, wiping
  local `checkpoints.db` along with it. Any run paused at `await_approval`
  during that window would silently lose its pending approval on resume:
  the checkpointer would have no history for that `thread_id`. A real
  Postgres instance isn't on the app host's disk at all, so it survives
  container recycling. `AsyncPostgresSaver` has no sync API, so this made
  the whole file async: `async def` endpoints, `await saver.setup()`,
  `.ainvoke()` instead of `.invoke()`. Graph node functions themselves
  stay synchronous — LangGraph runs sync nodes in a thread pool
  automatically under `ainvoke()`, so nothing in `graph/nodes/*.py`
  needed to change. Requires a real `DATABASE_URL` now (Neon/Supabase/
  Render Postgres all work) — not yet verified against a live Postgres
  instance end-to-end, only that the module imports and the FastAPI app
  builds correctly; do that verification before relying on it in
  production.

### Removed
- `ui.py` (Streamlit) and the `streamlit` dependency. Now that the React
  frontend + FastAPI backend are deployed and verified end-to-end (see
  [0.7.0] below), the Streamlit UI was a redundant, unmaintained second
  surface — it drove `compiled_graph` directly with `MemorySaver`, which
  can't survive across separate HTTP requests the way the deployed app
  needs to, so it was never going to be the production path. `graph/build.py`
  still exports `compiled_graph` (`MemorySaver`) as a local/ad-hoc
  convenience — e.g. for a REPL or future tests — just not as an app
  entry point anymore.
- `faiss-cpu`, `scikit-learn`, `langchain-community` from `pyproject.toml`
  — leftover from the pre-Pinecone TF-IDF/FAISS retrieval stack (see
  [0.5.0]); confirmed zero imports before removing. `uv sync` dropped 10
  packages total once transitive deps (`scipy`, `sqlalchemy`, `joblib`,
  etc.) were included.

## [0.7.0] — React frontend, deployed

### Added
- `app/main.py`: FastAPI backend exposing the compiled graph over HTTP
  (`POST /api/analyze`, `POST /api/resume/{thread_id}`). Compiles the
  graph with `SqliteSaver` (persistent, opened once at startup) instead
  of `ui.py`'s `MemorySaver` — a real HTTP API has "analyze" and
  "resume" land on separate requests, sometimes seconds apart, so the
  checkpointer has to survive between them, not just within one Python
  process's memory.
- `graph/build.py` now exports the uncompiled `graph` alongside
  `compiled_graph`, so callers needing a different checkpointer than
  `ui.py`'s `MemorySaver` can compile it themselves.
- `frontend/`: React + TypeScript (Vite) UI, same visual identity as the
  published architecture-diagram artifact (IBM Plex Mono/Sans; amber =
  approval gate, blue = reasoning, green = write, matching the graph's
  node roles). Renders evidence, diagnosis, independent review (with
  groundedness/risk/permission check pills), and the pending-approval
  gate with Approve/Reject driving the real `interrupt()`/resume flow.

### Deployed
- Backend on Render (`resolveflow-1h99.onrender.com`) — free tier, so
  it spins down after inactivity (~50s cold start on the first request
  after idle).
- Frontend on Vercel (`resolveflow-web-officialbidishas-projects.vercel.app`).
- Verified end-to-end on the live production URLs, both outcomes: a real
  issue reaching `escalate_to_human`, and a real issue reaching
  `pending_approval` → reject, confirming the SQLite-backed checkpointer
  actually persists state across genuinely separate HTTP requests in
  production, not just in a local test.

### Known issue
- Deploying via `deploy_to_vercel` hit a real platform quirk: a second
  deployment to an already-existing project consistently 403'd
  ("permission" error) regardless of payload size, while a first deploy
  to a brand-new project name always succeeded. Worked around by
  deploying the complete, final build in a single shot to a fresh
  project rather than iterating. New Vercel projects also default to
  "Vercel Authentication" (SSO-gated deployments) — disabled manually
  via Project Settings → Deployment Protection so the demo is actually
  publicly viewable.

## [Unreleased]

### Changed
- **Corpus grown from 40 single-repo issues (~130 chunks) to ~600 issues
  across 4 real repos (~2,750 chunks)**: `facebook/react`,
  `langchain-ai/langchain`, `microsoft/terminal`, `vercel/next.js`. A
  40-issue single-repo corpus meant a random real issue almost never had
  a genuine topical match to retrieve against — every "real diagnosis"
  demo required hand-constructed evidence.
- `ingest.py`'s `source` id is now repo-prefixed
  (`f"{repo}-issue-{number}"` instead of `f"issue-{number}"`) — plain
  issue numbers collide across repos (`facebook/react#10` and
  `langchain-ai/langchain#10` would otherwise both become `"issue-10"`,
  corrupting the citation id scheme).
- `ingest.py` now clears the index before re-ingesting
  (`index.delete(delete_all=True)`) — re-running it is idempotent again,
  since the id-scheme change would otherwise leave old-scheme vectors as
  stale duplicates rather than getting overwritten.

### Verified
- On the bigger corpus, a real, empty-body issue
  (`facebook/react#36932`, "experimental_taintUniqueValue throws
  RangeError for large binary values") retrieved two real near-duplicate
  reports with actual technical detail and produced a **correct**,
  specific root cause ("`String.fromCharCode.apply` exceeds the JS
  engine's max-argument limit on large buffers") — versus a confidently
  *wrong* diagnosis ("React DevTools extension compatibility issue") on
  the same query against the old 40-issue corpus, which retrieved three
  unrelated chunks. `independent_review` correctly escalated it anyway
  (severity: high always escalates by design) — grounded and correct
  doesn't override the risk gate.

### Known limitation
- `groundedness_ok` only checks that a citation id was among the
  *retrieved* snippets — never that the cited text actually *supports*
  the claim. The old-corpus `taintUniqueValue` run above is the concrete
  case: citations were technically "grounded" (retrieved ids) while the
  diagnosis was factually wrong. A real fix would need a semantic
  check — e.g. a second pass asking whether each citation's text actually
  entails the claim it's attached to — not just id membership.

### Fixed
- **`IssueEvidence.is_information_sparse` couldn't fire on real GitHub
  issues.** Old rule: body under 40 raw characters *and* zero comments.
  Empirically checked against ~380 real closed/open issues across
  `facebook/react`, `microsoft/terminal`, `denoland/deno`, `vercel/next.js`,
  `sveltejs/svelte`, `vitejs/vite` — zero matched. Issue templates pad
  every report past 40 characters with headers/checkboxes regardless of
  actual reporter effort (5th-percentile raw body length across the
  sample: 389 chars), and active repos almost always get at least one
  bot/triage comment, so `not self.comments` almost never holds either.
  Net effect: this classification branch was practically unreachable from
  real traffic.

  New rule: strip markdown template scaffolding (headers, checkbox lines,
  HTML comments) before measuring, drop the zero-comments requirement
  entirely (a triage comment says nothing about how much the *reporter*
  wrote), keep the 40-char threshold applied to what's left. Also handles
  a real edge case found during testing: some issue bodies contain
  literal `\n` text instead of real line breaks, which would otherwise
  make the whole body read as one line and get wrongly discarded as a
  single "header". Re-verified against the same ~380-issue sample: fires
  on 2.1% (2/96 in a spot-check), both genuinely low-signal real issues,
  zero false positives against a detailed real bug report used as a
  negative control.

### Known issue
- LangGraph logs a deprecation warning when deserializing the Pydantic
  schema types (`IssueEvidence`, `Diagnosis`, `ReviewResult`) from the
  checkpoint — msgpack doesn't recognize them as registered types yet.
  Harmless today; will need `allowed_msgpack_modules` before a future
  LangGraph version enforces `LANGGRAPH_STRICT_MSGPACK`.

### Next up
- `eval/` — scenario coverage across deterministic, sparse, and
  adversarial issues. Still empty.
- Tests for the node functions and the compiled graph.

## [0.6.0] — Approval-gated execution

### Added
- `graph/nodes/await_approval.py`: builds the exact GitHub comment/label
  execute will post — a fixed template for `deterministic` (failing CI),
  or built from `diagnosis.root_cause`/`recommended_next_steps` for an
  approved `ai_investigation` diagnosis — then pauses via LangGraph's
  `interrupt()`. Every path to `execute` goes through this one gate; none
  skip it.
- `execute`: implemented for real. Posts `state["proposed_action"]`
  **verbatim** via `tools/github_client.py` (`post_comment` + optional
  `add_label`) — never recomputes the action after a human approved it.
  Still refuses to run at all without `state["approved"] is True`,
  checked in the node itself as a second guarantee independent of graph
  routing.
- `graph/build.py`: compiled with a `MemorySaver` checkpointer (required
  for `interrupt()`/resume). `deterministic` and the `independent_review`
  `approve` outcome both route to `await_approval`, which then routes to
  `execute` only if `state["approved"]` — otherwise straight to `END`.
- `ui.py`: real approve/reject flow. Each analysis run gets its own
  `thread_id`; hitting `await_approval` shows the exact proposed
  comment/label with Approve/Reject buttons, which resume the paused
  thread via `Command(resume=True/False)`.

### Verified
- End-to-end through the real compiled graph (mocked GitHub reads/writes,
  real OpenAI + Pinecone calls): `ai_investigation` → approve → interrupt
  pauses with the exact proposed action → resume → `execute` posts that
  exact same content, confirmed by assertion, not inspection.
- `escalate_to_human` outcome routes to `END` with no crash, no proposed
  action generated.
- `execute` still raises `PermissionError` when called without
  `approved=True`, called directly.
- `deterministic` branch's `await_approval`/`execute` logic verified
  directly with synthetic state, not through a live run — `check_runs` is
  hardcoded `[]` in `fetch_evidence.py` (a pre-existing, deliberate scope
  cut noted in that file's own docstring, not something this change
  touches), so `classify` can't actually reach `deterministic` from a
  real GitHub fetch yet.

## [0.5.0] — Retrieval on real Pinecone data

### Changed
- **Retrieval corpus migrated from a local synthetic index to a real one.**
  `ingest.py` pulls closed issues from a live GitHub repo (`facebook/react`),
  chunks them, embeds them with `text-embedding-3-small`, and writes them
  into a Pinecone index (`resolveflow-issues`) — replacing the small
  hand-written `docs/runbook.md` / `docs/known_issues.md` corpus.
- `ingest.py` now creates the Pinecone index itself if it doesn't exist
  (`pc.has_index` / `pc.create_index`, `ServerlessSpec`), instead of
  assuming it was created manually via the console first, and resolves the
  index host dynamically — `PINECONE_INDEX_HOST` is no longer needed in
  `.env`.
- `tools/retrieval.py` rewritten to query that Pinecone index directly
  (`PineconeVectorStore.similarity_search`), replacing the old TF-IDF/FAISS
  index over `docs/*.md`. Same `retrieve_evidence(query, k)` contract as
  before, so `generate_diagnosis`/`independent_review` needed no changes.
  Verified end-to-end: real query → Pinecone → structured `Diagnosis` with
  a citation actually present in `retrieved_ids`.

## [0.4.0] — Diagnosis + independent review

### Added
- `generate_diagnosis`: real OpenAI (`gpt-4o-mini`) call with structured
  output (`Diagnosis` schema), grounded via RAG over `docs/*.md`
  (TF-IDF vectors + FAISS — deliberately not a real embedding model; see
  `tools/retrieval.py` docstring for why).
- `independent_review`: a **separate** OpenAI call that critiques the
  diagnosis, but the actual approve / escalate-to-human / reject gate is
  computed in code (citation-vs-retrieved-id check, severity allowlist) —
  never trusted from the LLM's self-report.
- `ai_investigation` branch wired end-to-end in `graph/build.py`.
- Verified live against real GitHub issues through both the compiled
  graph and the Streamlit UI.

### Still missing
- `interrupt()` / human-approval gate before `execute` — the "approve"
  branch currently routes straight to `END`, not to `execute`.

## [0.3.0] — Streamlit UI

### Added
- `ui.py`: a Streamlit front end that drives `compiled_graph` directly —
  paste an issue URL, watch it move through fetch → normalize → classify.

## [0.2.0] — Real evidence pipeline

### Added
- `fetch_evidence`: real GitHub REST API calls via `tools/github_client.py`.
- `normalize_evidence`: raw GitHub JSON → validated `IssueEvidence`.
- Switched the LLM provider from Anthropic to OpenAI (`langchain-openai`).
- `graph/build.py`: first working `StateGraph` — `fetch_evidence →
  normalize_evidence → classify`, with conditional routing on
  classification.

## [0.1.0] — Project skeleton

### Added
- `schemas/` — `IssueEvidence`, `Diagnosis`, `ReviewResult` (Pydantic).
- `tools/github_client.py` — GitHub REST client.
- `graph/state.py` — the shared `GraphState` TypedDict.
- `classify` node — rule-based routing into `deterministic` /
  `ai_investigation` / `human_review` (see the node's own docstring for
  why rule-based, not learned).
- `execute` node stubbed: raises unless `state["approved"] is True` —
  the permission check lives in the node itself, not just at an API
  boundary, so no future refactor can route around it. Logic itself is
  `NotImplementedError` (not yet built).

## [0.0.1] — Planning

### Added
- `PLAN.md` — original 5-day/2-person build plan (later compressed to a
  solo, thinner slice — see README "Status").
