# User Flow

How people move through AgenticFlow, from sign-in to hire. [← Back to README](README.md) · [Architecture →](ARCHITECTURE.md)

## Who uses it

| Role | Can do |
|---|---|
| **HR Admin** | Everything, plus managing users and roles |
| **Recruiter** | Create jobs, upload resumes, move candidates, schedule interviews, send offers |
| **Hiring Manager** | Review candidates, reports, and interview outcomes; approve decisions |
| **Interviewer** | See assigned candidates and give feedback. Contact details are hidden |

Everyone signs in with **Google**. The backend issues a JWT and checks the user's role on every request.

## 1 · Hiring: job to hire

```mermaid
flowchart LR
    A([Sign in]) --> B[Create job<br/>skills · experience · JD]
    B --> C[Bulk upload resumes]
    C --> D{{Celery worker<br/>parse + AI score}}
    D --> E[Ranked candidates<br/>ATS · JD match · verdict]
    E --> F[Candidate 360<br/>resume · fraud · BGV · activity]
    F --> G{Interview}
    G -->|AI avatar| H[Screening Agent<br/>proctored video]
    G -->|Phone| I[Telephonic Agent<br/>voice call]
    G -->|Human| J[Panel interview]
    H & I & J --> K[Report<br/>transcript + evaluation]
    K --> L{Human decision}
    L -->|Approve| M[Offer → Hired]
    L -->|Reject| N([Rejected])

    classDef ai fill:#ede9fe,stroke:#7c3aed,color:#3b0764
    classDef human fill:#dcfce7,stroke:#16a34a,color:#14532d
    class D,H,I ai
    class L,J human
```

**Pipeline stages:** `APPLIED → PROCESSING → SCREENING → SHORTLISTED → INTERVIEW → SELECTED → OFFER → HIRED` (or `REJECTED` / `WITHDRAWN`)

| Step | What the user sees | What happens underneath |
|---|---|---|
| Upload | Progress per resume, retry on failure | Files queued in Redis and parsed by a Celery worker |
| Score | ATS score, JD match %, matched/missing skills, a "Strong Hire" to "Not a Fit" verdict | LLM scoring, with a provenance flag on every score |
| Candidate 360 | One page with resume, fraud result, background check, and timeline | Fraud pipeline plus resume-grounded background verification |
| Interview | One form: choose AI, phone, or human, and optionally add it to the calendar | The server keeps the transcript; completed interviews can't be re-scored |
| Report | Q&A transcript, scores, recommendation | Generated only from what actually happened in the interview |
| Decide | Move stage, bulk actions, send offer | Role check on every change; every action logged to activity |

## 2 · Candidate side

```mermaid
flowchart LR
    A([Email / WhatsApp invite]) --> B[Open interview link]
    B --> C[Camera + mic check]
    C --> D[AI avatar asks<br/>resume-aware questions]
    D --> E[Answers recorded<br/>proctoring runs]
    E --> F([Done: recruiter gets report])
```

Proctoring runs in the browser: face and gaze detection (MediaPipe), tab-switch tracking, and voice identity checks.

## 3 · Fraud check

```mermaid
flowchart LR
    A[Resume / ID document] --> B[17 parallel checks<br/>ELA · fonts · metadata · QR<br/>PDF structure · Aadhaar/PAN · dates]
    B --> C[LLM reasoning<br/>combines signals]
    C --> D([Risk verdict + evidence])
```

## 4 · Policy Q&A (RAG)

```mermaid
flowchart LR
    A[Upload policy PDF] --> B[Extract rules<br/>confidence-gated]
    B --> C[Ask a question]
    C --> D{Found in rules<br/>or document?}
    D -->|Yes| E([Answer + page citation<br/>highlighted in PDF])
    D -->|No| F([Says 'not found'<br/>never guesses])
```

## 5 · HR Command Center

Type a request in plain English. The LLM plans the steps, runs only allowlisted HR tools, and shows exactly what each tool returned. Nothing is invented.
