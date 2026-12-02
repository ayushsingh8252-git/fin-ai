# Production-readiness audit — 2026-09-27

Full end-to-end pass across the whole app, compared against what a real production deployment
needs (not "does it demo well"). Read [[production-readiness-audit-2026-09-25]] first for
history — this file only restates a finding when its status changed. Everything below was
checked against current code/config/live systems this session, not assumed from commit messages.

## Bottom line

The core recruitment product (auth, RBAC, jobs/candidates/applications, interview scheduling,
AI/telephonic interviews, transcripts, reports, LLM rotation) is now genuinely real end to end —
verified with live API calls, a live LLM interview, and a live database migration, not just by
reading code. **One page (Onboarding) is still 100% fictional**, and a short list of
infrastructure/hygiene items remain. No fabricated success states were found anywhere in the
paths this session touched.

---

## Genuinely done (verified, not assumed)

**Auth / RBAC — the P0 from the 2026-09-25 audit is resolved.**
`ENVIRONMENT=production` is set on both the local `.env` and the EC2 `.env`, `deps.py`'s dev-user
bypass only fires when `ENVIRONMENT=="development"`, and 9 older tests that relied on that bypass
now fail under `ENVIRONMENT=production` and pass under `development` — which is itself proof the
gate is real, not a no-op. Every recruitment/agent/command-center route requires a valid JWT and a
role check at the DB row.

**HR Command Center.** Password/voice-gate removed; runs on real sign-in + role check. Tool
catalog is allowlisted for HR (16 tools) — no inbox/calendar reading, no non-HR connectors, no
seeded-placeholder scoring tools. Uploads a real resume PDF, plans with the real LLM (9-19s, not
the old 2.5s-timeout fake-plan fallback), and renders only what the API actually returned.

**Interview scheduling, AI avatar interview, telephonic interview, reports.** One endpoint for all
three modes. Google Calendar events are real API calls (event creation currently fails honestly —
see Open issues); no meet.google.com link is ever fabricated client-side. The server keeps its own
transcript (`interview_transcript.py`); a forged interviewer line gets a 409; a completed interview
can't be re-scored; a failed evaluation doesn't fabricate a score or close the interview. Live-
verified end to end with a real LLM interview (schedule → link → questions → answers → evaluation →
recruiter report) and a live Neon-backed run of the same flow.

**LLM rotation.** Screening/fraud LangChain chains previously never found the numbered Groq/Gemini
key pools and silently used generic fallback text with zero disclosure — now they do, and rotate
through every key before falling back to the next provider, with no duplicate requests on an
exhausted sweep. 9 new tests cover primary-success, primary-fail→fallback, cooldown, and no-repeat
behavior with a real fake-provider harness (no live keys needed to prove the logic).

**Fraud detection.** Confirmed real, not templated: `fraud_ela.py` does actual JPEG error-level
analysis (PIL/numpy), `fraud_font.py`/`fraud_metadata.py`/`fraud_qr.py` do real PDF font/metadata/QR
checks (fitz + rapidfuzz), consistent with the 20 fraud_*.py modules present. No canned "risk: 91%"
found anywhere in the current pipeline.

**Recruitment analytics.** Genuinely computed from real DB rows (`recruitment_analytics.py`) —
confirmed by reading every summary function, not just the endpoint names. `time_saved_summary`
explicitly returns `baseline_configured: False` and shows nothing rather than inventing an ROI
number when no real baseline data exists yet — this is the honest pattern the product should use
everywhere.

**Candidate scorecard placeholder is disclosed, not hidden.** `_placeholder_score()` still exists
(seeded 62-91 when no real interview/call has happened) but every caller — the orchestrator
endpoint, the hiring-automation UI, this session's HR Command Center exclusion — carries an
`is_real: false` flag through to a rendered "Placeholder — interview hasn't run yet" tooltip. This
is the correct pattern (never silently pass off a placeholder as real), just noting it still exists.

**Voice identification (BrewShield/proctoring backing) is real** — ECAPA-TDNN speaker embeddings
via SpeechBrain, confirmed loading and pre-warming on every backend startup, not a stub.

**Infra.** TLS is live (Caddy + Let's Encrypt on `hiringflow.duckdns.org` and the sslip.io host, EC2
confirmed 3+ weeks stable). Celery worker is running and healthy on prod. Health checks do real
DB/Redis pings. Prod JWT secret is a real random 64-char value (the local `.env`'s is a weak
human-readable placeholder — fine for local dev, never used in prod).

**Neon Postgres migration (this session).** Prod DB moved from SQLite to Neon: 646 rows copied and
verified (count-matched on every table), read + write paths smoke-tested from inside the prod
container before the cutover, public URLs and authenticated API calls confirmed 200 after the
switch. Rollback path preserved (`docker-compose.yml.bak_pre_neon_*`, untouched SQLite file).

**Type/lint health.** `tsc --noEmit` is clean across the whole frontend (0 errors). Backend imports
clean. 249/260 backend tests pass (see below for the 11 failures, all pre-existing or environment-
driven, none newly introduced).

---

## Genuinely left — ranked

**P0 — Onboarding page is still 100% fictional.** `frontend/.../onboarding/page.tsx` — every
employee, manager, and document is `INITIAL_EMPLOYEES`/`INITIAL_DOCS` hardcoded local state; the
one "sync" mechanism (`hiringSync.ts`) is explicit in its own docstring: *"No backend involved...
sessionStorage acting as the sync... this is a POC."* Adding an employee, uploading a "policy doc"
for onboarding, or accepting a hire does not persist anywhere — refresh or open a new tab and it's
gone. The only real backend call on the page is the unrelated `/api/v1/upload` (policy RAG
ingestion), not anything about the employee/onboarding data model. This has been flagged since
2026-09-25 and is unchanged. If this page is shown to an external tester, it will look like a
working onboarding tracker and isn't one.

**P0 — Google Calendar/Meet is currently broken in both environments.** `invalid_grant` on every
call, locally and on EC2 — the OAuth refresh token is dead. Most likely cause: the Google Cloud
OAuth consent screen is still in "Testing" mode, where Google force-expires refresh tokens after 7
days. The app's own error handling is correct here (calendar step reports "failed" with the real
reason, no fake event is created) — but until this is fixed, every interview you schedule with
"add to calendar" on will show a failed calendar step. Fix: publish the OAuth consent screen (or
re-run `backend/scripts/google_oauth_browser_setup.py` and update
`GOOGLE_OAUTH_REFRESH_TOKEN`/`NEON`-side `.env` — but re-testing will only need this again in 7
days if the app stays in Testing mode).

**P1 — Rate limiting still has the same gap the 2026-09-25 audit found, unchanged.** No
`@limiter.limit` on `upload.py`'s `/upload`/`/upload-url`, `hiring.py`'s `/parse-resumes`/
`/match`/`/bulk-send`, or `fraud.py`'s `/upload`/`/bundle` — all LLM-cost-bearing endpoints. An
external tester (or anyone hammering the "try it free" CTA this session added) can drive unbounded
LLM spend through these specific routes today.

**P1 — 2 real, non-flaky backend test failures, unchanged since 2026-09-25.**
`test_recruitment.py::test_broker_outage_fails_files_honestly_and_fast` (retries 8x instead of
failing fast once) and `test_retry_requeues_once_and_refuses_when_not_applicable` (409 instead of
the expected 200) — genuine bugs in the ingestion retry path around a Redis/Celery broker outage,
not test rot.

**P1 (new, found this session) — two secrets files in the outer repo aren't actually gitignored.**
`.env_aws` and `ngrok_temp.yml` (the latter holds a live ngrok authtoken) sit untracked in
`ai_engine/`, and the root `.gitignore`'s `.env.*` pattern does **not** match `.env_aws` (underscore,
not a dot) — confirmed via `git check-ignore`. Neither has ever been committed (checked git log),
but the safety net that's supposed to prevent it doesn't actually cover these two filenames, so a
future `git add -A` in that outer repo would stage real secrets. Trivial fix: add `.env_aws` and
`ngrok_temp.yml`/`ngrok.log` to `.gitignore` explicitly.

**P2 — CI workflow still can't run, unchanged since 2026-09-25.** `.github/workflows/ci.yml` uses
monorepo-relative paths (`apps/AI-Policy-Rule-Engine/backend`, `apps/hiring-automation`, ...) but
lives inside the standalone `AI-Policy-Rule-Engine` repo, which has no `apps/` directory at its
root — confirmed by listing the actual checkout. Every job in this workflow fails at the checkout
step regardless of code changes.

**P2 — Alembic still can't build a database from scratch, unchanged.** `main.py`'s startup still
runs `create_all()` plus a hand-rolled `ALTER TABLE` helper for every column added after the fact
(this session added two more columns to that helper) because deploys don't run `alembic upgrade
head`. It works, but it means the migration chain is decorative — the real schema source of truth
is the startup helper, not the 17 migration files.

**P2 — `POSTGRES_PASSWORD: policy` still hardcoded in docker-compose.yml.** Low real-world risk
(the episodic Postgres container isn't exposed outside the Docker network), but worth rotating out
of source control along with the other compose secrets.

**P2 — Duplicate, unwired `apps/AI-Policy-Rule-Engine/hiring-automation/` still exists** alongside
the actually-deployed top-level `apps/hiring-automation`. Confusable in any future audit; safe to
delete.

**P2 — Lint debt outside this session's touched files.** Whole-repo `eslint` shows 30 errors / 109
warnings (mostly `no-explicit-any` and unused vars) unrelated to anything changed this session —
pre-existing, not a regression, but real debt if a CI gate is ever turned on.

**P3 — WhatsApp outbound is still unverified against a real Meta Business API app.** The
implementation is real (real Graph API calls, real config-check, real 503 when unconfigured) but
has never been exercised against an actual Meta app/phone number in any session's history —
correctly reported as real code, unknown live behavior, not fabricated.

---

## Test suite, exact current numbers

Backend: **249 passed, 11 failed** out of 260 (full run, `ENVIRONMENT` unset/default). Of the 11:
- 9 fail *only* because `ENVIRONMENT=production` correctly disables the dev-auth bypass these
  older tests (document status, feedback, observability) never updated to authenticate properly —
  confirmed by re-running with `ENVIRONMENT=development`, where all 9 pass. Test-hygiene debt, not
  a product bug — and indirect proof the P0 auth fix from 09-25 is real.
- 2 are the genuine broker-outage/retry bugs above (unchanged from 09-25).

Frontend: `tsc --noEmit` clean, `next build` succeeds, whole-repo `eslint` at 30 errors (pre-
existing, see P2 above).
