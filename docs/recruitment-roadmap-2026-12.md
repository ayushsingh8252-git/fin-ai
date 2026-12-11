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

#29 feedback learning · #23 recruiter memory · #24 company policy in hiring prompts · #13 copilot across the whole pipeline · #15 LLM-written emails approved by a recruiter · #16 finding open interview slots · #35/#36 temporal facts and consolidation · #37 hybrid retrieval for candidate memory · #38 per-agent memory permissions · #1 specialist agent roles on the existing planner

## Skipped or postponed

- **Skipped:** #31 Mem0 (duplicates the Pinecone memory) · #33 Letta (clashes with the existing orchestrator) · expanding #6 video personality scoring (legal risk) · a full rewrite for #1
- **Postponed until after P2:** #32 Graphiti · #28 knowledge graph · #34 Graph RAG · #39 memory compression

## Progress

| Phase | Status | Commit |
|---|---|---|
| P0 | done: 16 new tests; full suite = baseline (5 failures that already failed before P0, 0 new) | see git log |
| P1 | done: 18 new tests; full suite = baseline (no new failures) | see git log |
| P2 | pending | — |
