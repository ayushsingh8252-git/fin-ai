# Recruitment + Memory Roadmap (December 2026)

This plan comes from a code audit of 40 checklist items: 20 recruitment features, 10 recruitment-memory features and 10 memory technologies. The percentages are estimates from reading the code, not measurements.

Starting point: about 39% across all 40 items.

Rules for every phase:
- Each phase ends with targeted tests plus the full backend suite. A phase may not add new failures beyond the baseline that already fails.
- Each phase is pushed to `origin/main` as its own commit.
- Nothing is faked. When a score, email or step did not really happen, the API says so (`status`, `*_is_real`, `reason`).

## P0: Fix what is broken or overstated

| # | Item | Change |
|---|---|---|
| — | Placeholder scores | The scheduling scorecard returns `null` instead of a seeded random 62–91 number when no real interview score exists |
| 21 | One candidate key | `memory.identity.resolve_subject()` maps an email or phone to one `cand:<id>` key, so screening (email) and telephonic (phone) memory join up |
| 22 | Episodic memory on prod | Interview history falls back to the main DB when the separate Postgres database is unreachable; the interviewer now reads the candidate's past sessions before asking questions |
| 20/30 | Real workflows | Workflow steps do real work (fraud scans are queued, invites are emailed). Runs execute in the background, can resume from the last unfinished step, and stop at a recruiter approval step |
| 3 | Multimodal resume upload | Recruitment upload accepts PDF, DOCX, PNG and JPG; scanned or image resumes are read with OCR |
| 18 | Hiring funnel analytics | Stage counts, stage-to-stage conversion, average days in each stage, and the slowest stage |
| 40 | Memory governance | One "delete candidate everywhere" function (HR admin only) covering SQL records, stored files, episodic memory, Pinecone facts and graph memory (Redis working memory expires on its own), plus a retention purge for old episodic memory |

Needs the user: re-authorising the Google OAuth token (#16) has to happen in a browser.

Also fixed in P0 (found during the work):
- Recruitment fraud scans always ended in "error": both callers invoked `run_scan(path, type)`, but `run_scan` is an async generator that also needs `scan_id`. Added `fraud_orchestrator.run_scan_sync`.
- The upload screen said "PDF/DOCX" while the backend accepted only PDF.
- Workflow endpoints had no RBAC or job scoping; they now use the same permission checks as the rest of recruitment.

## P1: Complete the hiring loop

| # | Item | Change |
|---|---|---|
| 14 | JD generator | `POST /recruitment/jobs/generate-jd` + a button on the job form |
| 27 | Decision history | Rejecting requires a reason code (advancing does not); when HR makes the decision, the scores at that moment are saved with it |
| 12 | Combined ranking | Per-job weights across resume match, interview, assessment and fraud results, with an explanation for each rank |
| 9 | Behavioral rubric | Interview evaluation scores named competencies using STAR evidence |
| 7 | Assessment submissions | Candidates submit a GitHub link, file or code for the generated assignment |
| 8 | Coding evaluator | Code checked with tests in a sandbox where one is configured (Judge0 or Piston), plus an LLM review of quality, correctness and complexity |
| 17 | Skill verification | Each resume skill is checked against interview, assessment and coding evidence |
| 25 | Cross-interview context | Contradictions between the resume, phone call and interview are flagged |
| 19 | Decision summary | One explainable summary per candidate that quotes its evidence |

How P1 behaves (and what it needs):
- **Coding evaluator (#8):** code runs only inside a Piston sandbox at `CODE_SANDBOX_URL`. Without that setting there is no test score: the result says `test_verified: false`, and the overall score uses the static checks and the LLM review only. Python is checked with `ast` and is never run on the server.
- **Assessments (#7):** each assignment gets a public link (`/assessment/<token>`) where the candidate submits code or a GitHub URL. Public GitHub repos are fetched without a token; set `GITHUB_TOKEN` for private repos or higher rate limits.
- **Combined ranking (#12):** a missing signal is left out and the weights are rescaled. It is never filled in as zero or as an average. Each rank shows what it was based on (for example "2/3 signals"). A candidate flagged for fraud is always ranked last.
- **Decision summary, skill check and consistency check (#19/#17/#25):** an AI finding is kept only if it quotes real evidence. If the LLM fails, a rules-only summary is returned and labelled as rules-only.

## P2: Intelligence layer

| # | Item | Change |
|---|---|---|
| 29 | Learning from decisions | `GET /recruitment/jobs/{id}/calibration` measures how well each score predicted the team's HR decisions (AUC, agreement, decisions that went against the resume score, reject reasons) and suggests ranking weights. A suggestion only: the ranking view's "Use these weights" fills the inputs, and nothing changes until Save |
| 23 | Recruiter memory | Stated preferences per recruiter (optionally per job; only the owner sees them) plus habits derived from their own decisions. Used as context for the copilot and email drafts, never to score a candidate |
| 24 | Company policy in hiring prompts | Hiring rules from the uploaded policy corpus are added to the JD generator, decision summary and copilot prompts as P1, P2... with document and page. With no hiring policy uploaded, prompts say so |
| 13 | Copilot | "Ask copilot" drawer on every recruitment page; scope follows the page (candidate / job / whole pipeline). Answers cite numbered context items; invented citations are dropped and an uncited answer is flagged |
| 15 | AI emails, sent by a person | The AI drafts next-round, rejection, follow-up, offer-note or custom emails; they are held as drafts until a recruiter edits and approves them. Sent or failed is recorded on the timeline. Rejection drafts never state the internal reason |
| 16 | Open interview slots | Google Calendar free/busy for the interviewers, weekdays 9:00 to 18:00 in the recruiter's time zone. When Google is not connected it says so and suggests no times; calendars it could not read are listed |
| 35/36 | Temporal facts + consolidation | Facts record `observed_at`; a newer fact about the same attribute (or the same wording) marks older ones superseded instead of deleting them. Retrieval returns current facts, and `as_of=` returns what was known on a date |
| 37 | Hybrid candidate-memory search | Semantic facts (Pinecone) + BM25 over stored session summaries and transcripts, merged with reciprocal rank fusion; still answers from keywords when Pinecone is down |
| 38 | Per-agent memory permissions | One policy table (`memory/permissions.py`): for example, the interviewer agent sees earlier interview and phone-screen summaries but not transcripts, the fraud agent gets no interview content, and the students demo and any unlisted agent get nothing |
| 1 | Specialist agent roles | Command Center requests go to a screener, scheduler, outreach or research specialist, each limited to its own tools (keyword router, no extra LLM call). Mixed requests go to the generalist; the role can also be picked by hand |

## Skipped or postponed

- **Skipped:** #31 Mem0 (duplicates the Pinecone memory) · #33 Letta (clashes with the existing orchestrator) · expanding #6 video personality scoring (legal risk) · a full rewrite for #1
- **Postponed until after P2:** #32 Graphiti · #28 knowledge graph · #34 Graph RAG · #39 memory compression

## Progress

| Phase | Status | Commit |
|---|---|---|
| P0 | done: 16 new tests; full suite = baseline (5 failures that already failed before P0, 0 new) | see git log |
| P1 | done: 18 new tests; full suite = baseline (no new failures) | see git log |
| P2 | done: 26 new tests; full suite = baseline (no new failures) | see git log |
