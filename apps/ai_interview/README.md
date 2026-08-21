# Screening Agent — Live Proctoring Demo

![React](https://img.shields.io/badge/React-61DAFB?style=flat-square&logo=react&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white) ![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat-square&logo=vite&logoColor=white) ![MediaPipe](https://img.shields.io/badge/MediaPipe-0097A7?style=flat-square&logo=google&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-005571?style=flat-square&logo=fastapi)

**Click "Start Live Demo" and your real camera turns on — multi-face detection, gaze tracking, and tab-switch detection then run live against it, entirely in the browser. No server. No upload. No mock data pretending to be a webcam feed.**

That's the whole pitch: most "AI proctoring" demos on the web are a video loop with a fake red banner timed to a `setTimeout`. This one is computer vision actually running, in real time, against whatever your camera sees the moment you switch tabs or someone else leans into frame — and it's been verified end-to-end with real Playwright automation against a real (fake-device) camera feed and real MediaPipe inference, not just eyeballed.

This isn't a one-off: the proctoring hook here (`useProctoring.ts`) was carried into and extended for the production **Screening Agent** inside [AgenticFlow AI](../AI-Policy-Rule-Engine), the platform this landing page is built for — 380 lines here, 576 there. What you're looking at is the code the real product runs.

## What's here

```
ai_interview/
  frontend/   React + TypeScript + Tailwind (Vite). The whole landing page + live camera demo.
  backend/    Minimal FastAPI service. One job: log "Schedule a Demo" form submissions.
```

## Quick start

**Frontend** (this alone gets you the full live proctoring demo):

```bash
cd frontend
npm install
npm run dev
```

Open the printed `http://localhost:5173` URL and hit **Start Live Demo**.

**Backend** (only needed so the "Schedule a Demo" form has somewhere to land — everything else works without it):

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Demo requests land in `backend/demo_requests.jsonl` (one JSON object per line) — inspect with `cat` or `tail -f` while testing. `frontend/.env`'s `VITE_API_BASE` points at `http://localhost:8000`; change it if your backend runs elsewhere.

## The live proctoring demo

This is the centerpiece of the hero section, replacing the two stock-photo video boxes from the original mock with:
- **Top box**: your real front camera (`getUserMedia`), live.
- **Bottom box**: the AI interviewer avatar (static image, per design).

Clicking **Start Live Demo** turns on your camera and runs, entirely
client-side (no server, no upload — see `frontend/src/hooks/useProctoring.ts`):

1. **Face presence + multi-face detection** — MediaPipe `FaceLandmarker`
   (`@mediapipe/tasks-vision`) runs against the video feed. No face for
   >3s, or more than one face, gets flagged.
2. **Gaze / looking-away detection** — same model call also returns face
   landmarks (including iris points); a simple head-pose ratio (nose
   position relative to the face bounding box) flags sustained
   (>2.5s) looking-away.
3. **Tab-switch / focus-loss detection** — plain `visibilitychange` +
   `window.blur` listeners, active only while the demo is live. Zero ML,
   highest signal-to-effort ratio, per spec.

All three feed one live state: an **integrity score** (starts at 100,
deducted per flag type), a **live activity log** (timestamped flag
history), and a **red alert banner overlaid directly on the video** the
instant something's flagged — so switching tabs or having someone else
step into frame is visibly, immediately reflected on screen, live.

Bounding boxes are drawn over detected faces on a canvas overlay (green =
OK, red = flagged) so you can see exactly what the model is tracking.

Nothing is uploaded: the camera stream and all inference stay in the
browser tab.

### Verified end-to-end

This was tested with real Playwright automation against a live camera
feed (Chromium's fake video device) and real MediaPipe model inference —
not just visual inspection:
- Camera goes live, MediaPipe loads and runs `detectForVideo` per frame.
- With no face in frame, integrity score correctly drops after the 3s
  grace period (100 → 85 → 70 as repeated "no face" flags fire).
- Simulating a tab switch correctly increments the tab-switch counter,
  drops the integrity score, adds a log entry, and shows the on-video
  alert banner.
- The Schedule Demo form correctly posts to the backend and the lead
  lands in `demo_requests.jsonl`.

## Design reference

The hero mock, "Create in Minutes," "Descriptive Interview Reports," and
"Detailed Interview Reports" sections were built to match the reference
screenshots in this folder. Two changes from the original mock, per
request:
- The two stock-photo video boxes were replaced: one with a real live
  camera feed, one with the provided AI-interviewer image
  (`frontend/src/assets/ai-interviewer.png`).
- Candidate report photos use initials-avatar placeholders instead of
  stock photography.

## Current scope

This is a landing page with one genuinely real interactive demo, not the
full interview product — that lives in AgenticFlow AI's Screening Agent,
which this page's proctoring hook now also powers. Per explicit scope,
"Schedule a Demo" **just logs the request** here (JSON-lines file) — no
email, CRM, or Slack integration. `backend/main.py`'s `schedule_demo`
handler is the place to add one when you need it.
