# Architecture

How AgenticFlow is built and deployed. [← Back to README](README.md) · [User Flow →](USER_FLOW.md)

## System overview

```mermaid
flowchart TB
    U([Browser]) -->|HTTPS| C[Caddy<br/>TLS · Let's Encrypt]
    C --> FE[Next.js 16 frontend<br/>React 19 · Tailwind]
    C --> BE[FastAPI backend<br/>JWT + RBAC]
    FE -->|/api| BE

    BE --> R[(Redis<br/>queue · cache · working memory)]
    R --> W[Celery worker<br/>resume parsing + scoring]
    BE --> PG[(Neon Postgres<br/>jobs · candidates · interviews)]
    W --> PG
    BE --> PC[(Pinecone<br/>vector search)]

    BE --> LLM{{LLM pool<br/>Groq → Gemini}}
    BE --> EXT[External services<br/>Sarvam voice · WhatsApp · SMTP<br/>Google Calendar · Tavily]
    BE -.traces + cost.-> LF[Langfuse]

    classDef store fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    classDef ai fill:#ede9fe,stroke:#7c3aed,color:#3b0764
    class R,PG,PC store
    class LLM,LF ai
```

**Production:** AWS EC2 running Docker Compose (`backend`, `celery-worker`, `frontend`, `redis`, `caddy`), with Postgres on Neon.

## Backend layout

```
backend/app/
  api/            REST routers: recruitment, interview, screening, telephonic, fraud, query, agent, ...
  services/       business logic: 77 modules (RAG, fraud_*, interview_*, llm_*, resilience)
  agent_tools/    LLM tool catalog + plan-then-execute planner (HR Command Center)
  mcp/            connectors: Slack, Teams, Jira, GitHub, Salesforce, SAP, SharePoint, Google
  memory/         5-tier agent memory + orchestrator
  worker.py       Celery tasks
  models.py       SQLAlchemy models: roles, stages, provenance
```

## RAG pipeline

```mermaid
flowchart LR
    Q[Question] --> G[Guardrails]
    G --> CA{Redis cache}
    CA -->|miss| H[Hybrid retrieval<br/>dense bge-base + BM25]
    H --> RRF[Reciprocal Rank Fusion]
    RRF --> CR[CRAG grader<br/>relevant enough?]
    CR -->|low| AR[ARAG: re-search<br/>or web fallback]
    CR -->|high| RR[Optional cross-encoder rerank]
    AR --> RR
    RR --> L[LLM answer]
    L --> A([Answer + page / bbox citation])
    CA -->|hit| A
```

Ingestion runs six stages: `Parse → Chunk → Detect → Classify → Extract → Validate`. Rules below 70% confidence are dropped, and the rest are indexed in both Pinecone (vectors) and SQL (structured rules). Each query gets a `request_id` and a stored trace, which you can fetch with `GET /api/v1/observability/trace/{id}`.

## Reliability

| Mechanism | What it protects |
|---|---|
| Circuit breaker + exponential backoff (`services/resilience.py`) | Every external call: LLMs, Pinecone, web search, voice, SMTP |
| Key rotation across Groq, then Gemini, key pools | One provider or key going down; every key is tried before moving to the next provider, with no repeated calls |
| Local cosine-similarity fallback | RAG keeps answering from indexed content during a Pinecone outage |
| Fail-open optional services | A missing credential turns off only that feature |
| Celery worker + retry endpoint | Resume parsing doesn't block API requests, and failed uploads can be retried |
| Real `/health` checks | Pings the database and Redis instead of always returning "ok" |

## Agent memory (5 tiers)

| Tier | Store | Holds |
|---|---|---|
| Working | Redis | The live interview or call session (TTL'd) |
| Episodic | Postgres | One record per finished session |
| Semantic | Pinecone (`agent-memory`) | Embedded facts, searchable across agents |
| Shared | SQL | Roles, JDs, policies, SOPs |
| Graph | SQL + networkx | Candidate ↔ role ↔ team relationships |

## Security

- Google Sign-In issues a JWT, and **role checks run against the database row** on every recruitment, agent, and command-center route
- Interviewers never see candidate contact details
- The Command Center can call only an **allowlist of 16 HR tools**: no inbox reading and no unrelated connectors
- The server keeps its own interview transcript, so forged answers get a `409`
- The dev auth bypass works only when `ENVIRONMENT=development`

## Tech stack

| Layer | Stack |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind v4, Framer Motion, shadcn/ui, react-pdf, MediaPipe |
| Backend | FastAPI, SQLAlchemy, Pydantic, Celery |
| AI | Groq + Gemini (rotating key pools), LangChain, Sentence-Transformers, BM25, SpeechBrain (voice ID) |
| Data | Neon Postgres, Redis, Pinecone |
| Ops | Docker Compose, AWS EC2, Caddy, Langfuse |
