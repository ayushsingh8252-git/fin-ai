<div align="center">

# AgenticFlow AI

**AI recruiting + policy intelligence platform: screens, interviews, and fraud-checks candidates, answers policy questions with page-level citations, and never acts without a human's approval.**

### 🔗 [**Live app → hiringflow.duckdns.org**](https://hiringflow.duckdns.org)

<sub>Running on AWS EC2 · Sign in with Google</sub>

[User Flow](USER_FLOW.md) · [Architecture](ARCHITECTURE.md) · [Case Study](docs/technical-case-study.md) · [Audit Trail](docs/)

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=flat-square&logo=fastapi)
![Next.js](https://img.shields.io/badge/Next.js_16-000000?style=flat-square&logo=next.js)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Postgres](https://img.shields.io/badge/Neon_Postgres-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)
![Celery](https://img.shields.io/badge/Celery-37814A?style=flat-square&logo=celery&logoColor=white)
![Pinecone](https://img.shields.io/badge/Pinecone-000000?style=flat-square&logo=pinecone)
![AWS](https://img.shields.io/badge/AWS_EC2-FF9900?style=flat-square&logo=amazonec2&logoColor=white)

![AgenticFlow](hero.png)

</div>

## What it does

| | Product | In one line |
|---|---|---|
| 🧑‍💼 | **Recruitment** | Jobs → bulk resume upload → AI parsing & scoring → AI avatar / phone / human interviews → reports → offer. Role-based (HR admin, recruiter, hiring manager, interviewer). |
| 🕵️ | **Fraud detection** | 17 forensic checks (error-level analysis, fonts, PDF structure, metadata, QR, Aadhaar/PAN, chronology) fused into one reasoned verdict. |
| 📚 | **Policy RAG** | Upload HR/compliance PDFs → ask questions → answers cite the exact page and highlight the sentence. Says "not found" instead of guessing. |
| 🎛️ | **HR Command Center** | Plain-English requests ("shortlist backend candidates for job 4") planned and run by an LLM over an allowlisted tool catalog. |

## Why it stands out

- **Retrieval that holds up:** hybrid dense + BM25 search fused with Reciprocal Rank Fusion, self-correcting CRAG/ARAG, and an optional cross-encoder reranker. Every query leaves a trace you can inspect.
- **Built to survive outages:** a hand-written circuit breaker and backoff around every external call. LLM keys rotate through a Groq → Gemini pool, and retrieval falls back to a local index when Pinecone is down.
- **Honest by design:** scores carry a provenance flag, and placeholder values are labelled as placeholders. A failed evaluation never invents a score, and the server keeps its own interview transcript so forged answers are rejected.
- **Human gate enforced in code:** stage changes, offers, and onboarding need an authorised role (JWT + RBAC checked on the database row). A disabled button alone doesn't count as a gate.
- **Actually deployed:** Dockerised FastAPI + Next.js + Celery worker on EC2, Caddy TLS, Neon Postgres, and Langfuse LLM tracing with per-call cost.
- **Tested:** 249/260 backend tests pass (the failures are documented in the [latest audit](docs/production-readiness-audit-2026-09-27.md)), and `tsc` is clean.

## Quick start

```bash
cp .env.example .env          # GEMINI_API_KEY or GROQ_API_KEY is the only must-have
docker compose up --build     # redis · postgres · backend · celery-worker · frontend
```

Frontend → `http://localhost:3000`  ·  API → `http://localhost:8000/health`

Optional services (Pinecone, Sarvam voice, SMTP, Google Calendar, WhatsApp) **fail open**: if one isn't configured, only that feature turns off and the rest of the app keeps running.

## Honest status

Everything above is verified against the running system. The dated reports in [`docs/`](docs/) record what's live versus still in progress. Open items:

- The **Onboarding** page is still a UI prototype with no backend.
- **Google Calendar** event creation needs its OAuth token re-authorised. It reports the failure instead of faking an event.

## Author

**Ayush Singh** · [GitHub](https://github.com/ayushrajput8252-dev) · [LinkedIn](https://www.linkedin.com/in/ayush-singh-aiml/) · MIT [License](LICENSE)
