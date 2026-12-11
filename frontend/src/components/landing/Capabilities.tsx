"use client";

import { useRef, useState } from "react";
import { useMotionValueEvent, useScroll } from "framer-motion";
import Link from "next/link";
import { ArrowRight, BriefcaseBusiness, Check, FileText, GraduationCap, Link2, Mail, Mic, X } from "lucide-react";

/** Platform Capabilities, scroll-driven. Every step reads left to right the
 * same way: IN (what you give it) → AI (the agent doing the work, line by
 * line) → OUT (what you get). The page scroll is the playhead: scrolling down
 * plays the step, scrolling up rewinds it, and after a step completes the
 * track glides to the next one. Sample data. */

const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
const lerp = (a: number, b: number, t: number) => Math.round(a + (b - a) * t);

/* Phases of one step, from its local progress q (0 → 1). */
const phases = (q: number) => ({
  inp: clamp01(q / 0.14),
  c1: clamp01((q - 0.14) / 0.1),
  ag: clamp01((q - 0.24) / 0.42),
  c2: clamp01((q - 0.66) / 0.1),
  out: clamp01((q - 0.76) / 0.24),
});
/** Item i of n is shown once progress r has reached it. */
const seen = (r: number, i: number, n: number) => r > 0 && r * n > i;

function Reveal({ on, children, className = "" }: { on: boolean; children: React.ReactNode; className?: string }) {
  return (
    <div className={`transition-all duration-500 ease-out ${on ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0"} ${className}`}>{children}</div>
  );
}

/* ── frames ────────────────────────────────────────────────────── */

function Frame({ tag, title, done, children }: { tag: "IN" | "OUT"; title: string; done?: boolean; children: React.ReactNode }) {
  return (
    <div className={`flex h-full flex-col rounded-[24px] bg-[#fffdf9] p-5 transition-shadow duration-700 ${done ? "shadow-[inset_0_0_0_1.5px_rgba(124,92,246,0.55),0_24px_50px_-24px_rgba(124,92,246,0.45)]" : "shadow-[inset_0_0_0_1px_var(--fin-line),0_18px_40px_-26px_rgba(58,48,30,0.3)]"}`}>
      <div className="flex items-center gap-2">
        <span className={`rounded-md px-1.5 py-0.5 font-mono text-[9.5px] font-semibold tracking-wider ${tag === "IN" ? "bg-zinc-100 text-zinc-600" : "bg-violet-100 text-violet-700"}`}>{tag}</span>
        <span className="text-[12px] text-zinc-500">{tag === "IN" ? "What goes in" : "What you get"}</span>
        {done && <Check className="ml-auto h-4 w-4 text-violet-600" />}
      </div>
      <p className="mt-2 font-serif text-[1.25rem] leading-tight text-zinc-900">{title}</p>
      <div className="mt-3 flex-1 space-y-2">{children}</div>
    </div>
  );
}

function Agent({ name, lines, r }: { name: string; lines: [string, boolean?][]; r: number }) {
  const n = lines.length;
  const doneAll = r >= 1;
  return (
    <div className="fin-dark relative isolate flex h-full flex-col overflow-hidden p-5">
      <div aria-hidden className="fin-grid-bg pointer-events-none absolute inset-0 -z-10 [mask-image:linear-gradient(180deg,black,transparent_85%)]" />
      <div className="flex items-center gap-2">
        <span className="rounded-md bg-violet-500/25 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold tracking-wider text-violet-200">AI</span>
        <span className="text-[12px] text-zinc-400">Doing the work</span>
        <span className={`ml-auto flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider ${doneAll ? "text-emerald-400" : r > 0 ? "text-violet-300" : "text-zinc-500"}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${doneAll ? "bg-emerald-400" : r > 0 ? "animate-pulse bg-violet-400" : "bg-zinc-600"}`} />
          {doneAll ? "done" : r > 0 ? "working" : "waiting"}
        </span>
      </div>
      <p className="mt-2 font-serif text-[1.25rem] leading-tight text-white">{name}</p>
      <ol className="mt-4 space-y-2.5">
        {lines.map(([t, ok = true], i) => {
          const st = r * n >= i + 1 ? "done" : r * n > i ? "run" : "wait";
          return (
            <li key={t} className={`flex items-center gap-2.5 text-[13px] transition-colors duration-300 ${st === "wait" ? "text-zinc-600" : st === "run" ? "text-white" : ok ? "text-zinc-300" : "text-red-300"}`}>
              <span className="flex h-5 w-5 shrink-0 items-center justify-center">
                {st === "wait" && <span className="h-1.5 w-1.5 rounded-full bg-zinc-600" />}
                {st === "run" && <span className="h-4 w-4 animate-spin rounded-full border-2 border-violet-400 border-t-transparent" />}
                {st === "done" && (ok
                  ? <span className="flex h-5 w-5 items-center justify-center rounded-full bg-violet-500 text-white"><Check className="h-3 w-3" /></span>
                  : <span className="flex h-5 w-5 items-center justify-center rounded-full bg-red-500 text-white"><X className="h-3 w-3" /></span>)}
              </span>
              {t}
            </li>
          );
        })}
      </ol>
      <div className="mt-auto h-1 overflow-hidden rounded-full bg-white/10">
        <div className="h-full rounded-full bg-gradient-to-r from-violet-500 to-fuchsia-400" style={{ width: `${r * 100}%` }} />
      </div>
    </div>
  );
}

/** Arrow between frames: fills as work flows from one to the next. */
function Flow({ p }: { p: number }) {
  return (
    <div className="relative mx-1.5 flex items-center justify-center">
      <div className="relative h-[2px] w-full overflow-hidden rounded-full bg-zinc-300/60">
        <div className="absolute inset-y-0 left-0 bg-violet-500" style={{ width: `${p * 100}%` }} />
      </div>
      {p > 0 && p < 1 && (
        <span className="absolute h-2.5 w-2.5 -translate-x-1/2 rounded-full bg-violet-500 shadow-[0_0_12px_rgba(139,92,246,0.9)]" style={{ left: `${p * 100}%` }} />
      )}
      <svg className={`absolute -right-1 h-3 w-3 transition-colors ${p >= 1 ? "text-violet-500" : "text-zinc-300"}`} viewBox="0 0 12 12"><path d="M3 1l6 5-6 5" fill="none" stroke="currentColor" strokeWidth="2" /></svg>
    </div>
  );
}

/* ── small pieces used inside frames ───────────────────────────── */

const Doc = ({ icon: Icon = FileText, name, note }: { icon?: React.ElementType; name: string; note?: string }) => (
  <div className="flex items-center gap-2.5 rounded-xl bg-[#f4f2ee] px-3 py-2">
    <Icon className="h-4 w-4 shrink-0 text-zinc-500" />
    <span className="truncate text-[12.5px] text-zinc-800">{name}</span>
    {note && <span className="ml-auto shrink-0 text-[10.5px] text-zinc-500">{note}</span>}
  </div>
);
const Quote = ({ children }: { children: React.ReactNode }) => (
  <div className="rounded-xl rounded-tl-sm bg-zinc-900 px-3 py-2 text-[12.5px] text-white">{children}</div>
);
const Chip = ({ children, tone = "ok" }: { children: React.ReactNode; tone?: "ok" | "miss" }) => (
  <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] ${tone === "ok" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>{children}</span>
);
const Meter = ({ value, label, from = 0 }: { value: number; label: string; from?: number }) => (
  <div>
    <div className="flex items-end justify-between">
      <span className="text-[12px] text-zinc-500">{label}</span>
      <span className="font-serif text-[1.7rem] leading-none tabular-nums text-zinc-900">{value}<span className="text-[13px] text-zinc-400">%</span></span>
    </div>
    <div className="relative mt-2 h-1.5 overflow-hidden rounded-full bg-zinc-200">
      {from > 0 && <div className="absolute inset-y-0 left-0 bg-zinc-400" style={{ width: `${from}%` }} />}
      <div className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-violet-600 to-fuchsia-500" style={{ width: `${value}%` }} />
    </div>
  </div>
);
const Row = ({ name, score, r, tone }: { name: string; score: number; r: number; tone?: string }) => (
  <div className="flex items-center gap-2.5">
    <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[10px] font-semibold text-white ${tone ?? "bg-zinc-800"}`}>{name[0]}</span>
    <span className="w-24 shrink-0 truncate text-[12px] text-zinc-800">{name}</span>
    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-200"><div className="h-full rounded-full bg-violet-500" style={{ width: `${score * r}%` }} /></div>
    <span className="w-7 text-right font-mono text-[11px] tabular-nums text-zinc-600">{lerp(0, score, r)}</span>
  </div>
);
const typed = (s: string, r: number) => s.slice(0, Math.round(s.length * r));

/* ── the steps ─────────────────────────────────────────────────── */

type Step = {
  num: string; label: string; blurb: string;
  inTitle: string; input: (r: number) => React.ReactNode;
  agent: string; lines: [string, boolean?][];
  outTitle: string; output: (r: number) => React.ReactNode;
};

const HR_STEPS: Step[] = [
  {
    num: "01", label: "Source", blurb: "You describe the role in one line and drop in the resumes. The agents write the job post, read every resume and rank everyone against it.",
    inTitle: "One line and a pile of resumes",
    input: (r) => <>
      <Reveal on={seen(r, 0, 2)}><Quote>&ldquo;Hire a backend engineer, 3+ years of Python.&rdquo;</Quote></Reveal>
      <Reveal on={seen(r, 1, 2)}><Doc name="resumes.zip" note="142 files" /></Reveal>
    </>,
    agent: "Job Writer → Reader → Ranker",
    lines: [["Write the job post"], ["Read all 142 resumes"], ["Score each one against the job"], ["Keep the best 12"]],
    outTitle: "A ranked shortlist",
    output: (r) => <>
      <Row name="Ananya K." score={91} r={r} tone="bg-violet-600" />
      <Row name="Meera S." score={84} r={r} />
      <Row name="Rohit P." score={74} r={r} />
      <Reveal on={r >= 1}><p className="text-[11.5px] text-zinc-500">+ 9 more, each with a written reason</p></Reveal>
    </>,
  },
  {
    num: "02", label: "Verify", blurb: "Before anyone gets a call, the Document Checker inspects every file the way an auditor would — and tells you exactly what's wrong.",
    inTitle: "Their documents",
    input: (r) => <>
      {[["resume.pdf", "Ananya"], ["salary_slip.pdf", "Ananya"], ["aadhaar.jpg", "Ananya"]].map(([f, w], i) => (
        <Reveal key={f} on={seen(r, i, 3)}><Doc name={f} note={w} /></Reveal>
      ))}
    </>,
    agent: "Document Checker",
    lines: [["Fonts match the issuer"], ["No edits after the issue date"], ["Salary numbers add up", false], ["ID number format is valid"]],
    outTitle: "What it found",
    output: (r) => <>
      <div className="flex items-end gap-2"><span className="font-serif text-[2.2rem] leading-none text-emerald-700">{lerp(0, 11, r)}</span><span className="pb-1 text-[12px] text-zinc-500">candidates clear</span></div>
      <Reveal on={r > 0.5}>
        <div className="rounded-xl bg-red-50 px-3 py-2 text-[12px] text-red-800 shadow-[inset_0_0_0_1px_rgba(220,38,38,0.2)]">
          <b>1 flagged:</b>{" "}a salary slip whose take-home pay doesn&rsquo;t match its own totals.
        </div>
      </Reveal>
    </>,
  },
  {
    num: "03", label: "Interview", blurb: "The AI Interviewer phones each candidate, asks the role's questions, digs into their answers and listens for anyone helping them.",
    inTitle: "11 people to call",
    input: (r) => <>
      <Reveal on={seen(r, 0, 2)}>
        <div className="flex -space-x-1.5">{["A", "M", "R", "J", "T", "S", "K"].map((c, i) => <span key={c} className={`flex h-8 w-8 items-center justify-center rounded-full border-2 border-white text-[11px] font-semibold text-white ${i === 0 ? "bg-violet-600" : "bg-zinc-700"}`}>{c}</span>)}<span className="flex h-8 w-8 items-center justify-center rounded-full border-2 border-white bg-zinc-200 text-[10px] text-zinc-600">+4</span></div>
      </Reveal>
      <Reveal on={seen(r, 1, 2)}><Doc icon={Mic} name="Phone screen · about 15 min each" /></Reveal>
    </>,
    agent: "AI Interviewer",
    lines: [["Call Ananya"], ["Ask 6 questions for the role"], ["Follow up on her answers"], ["Check only one voice is speaking"]],
    outTitle: "Interview notes",
    output: (r) => <>
      <Reveal on={seen(r, 0, 3)}><p className="rounded-xl bg-[#f4f2ee] px-3 py-2 text-[12px] text-zinc-600"><b className="text-zinc-900">AI:</b> How did you handle the traffic spike?</p></Reveal>
      <Reveal on={seen(r, 1, 3)}><p className="rounded-xl bg-violet-50 px-3 py-2 text-[12px] text-violet-900"><b>Ananya:</b> We moved to a queue when it hit 40k events a minute…</p></Reveal>
      <Reveal on={seen(r, 2, 3)}><div className="flex items-center justify-between"><Chip>Only one voice ✓</Chip><span className="font-serif text-[1.5rem] text-zinc-900">8.6<span className="text-[12px] text-zinc-400">/10</span></span></div></Reveal>
    </>,
  },
  {
    num: "04", label: "Decide", blurb: "The Decision Helper puts ranking, document checks and interviews side by side and recommends who to meet — with the reason for every call.",
    inTitle: "Everything so far",
    input: (r) => <>
      {[["12 ranked candidates", "Source"], ["1 document flagged", "Verify"], ["11 interview scores", "Interview"]].map(([t, w], i) => (
        <Reveal key={t} on={seen(r, i, 3)}><Doc name={t} note={w} /></Reveal>
      ))}
    </>,
    agent: "Decision Helper",
    lines: [["Combine scores, checks and calls"], ["Drop anyone who failed a check"], ["Rank by evidence, not keywords"], ["Write a reason for each"]],
    outTitle: "Who to meet",
    output: (r) => <>
      {([["Advance", 4, "bg-emerald-500"], ["Hold", 3, "bg-amber-400"], ["Not now", 4, "bg-zinc-300"]] as const).map(([l, n, c], i) => (
        <Reveal key={l} on={seen(r, i, 3)}>
          <div className="flex items-center gap-2.5"><span className={`h-2.5 w-2.5 rounded-full ${c}`} /><span className="flex-1 text-[13px] text-zinc-800">{l}</span><span className="font-serif text-[1.3rem] text-zinc-900">{n}</span></div>
        </Reveal>
      ))}
      <Reveal on={r >= 1}><p className="text-[11.5px] text-zinc-500">e.g. Ananya — clear system-design answers, documents verified.</p></Reveal>
    </>,
  },
];

const STUDENT_STEPS: Step[] = [
  {
    num: "01", label: "Read", blurb: "You add your resume and the job link. The Job Reader works out what the job really asks for and how much of it you already have.",
    inTitle: "Your resume and the job",
    input: (r) => <>
      <Reveal on={seen(r, 0, 2)}><Doc name="riya_resume.pdf" note="2 pages" /></Reveal>
      <Reveal on={seen(r, 1, 2)}><Doc icon={Link2} name="nimbus.com/careers/backend" /></Reveal>
    </>,
    agent: "Job Reader",
    lines: [["Open the job post"], ["Pull out the 14 skills it asks for"], ["Read your resume"], ["Compare the two"]],
    outTitle: "How well you fit",
    output: (r) => <>
      <Meter value={lerp(0, 78, r)} label="Match with this job" />
      <Reveal on={r > 0.3}><div className="flex flex-wrap gap-1">{["Python", "FastAPI", "Docker", "SQL"].map((k) => <Chip key={k}><Check className="h-3 w-3" />{k}</Chip>)}</div></Reveal>
      <Reveal on={r > 0.7}><div className="flex flex-wrap gap-1"><Chip tone="miss">missing: Kafka</Chip><Chip tone="miss">missing: Go</Chip></div></Reveal>
    </>,
  },
  {
    num: "02", label: "Research", blurb: "Three helpers work at once: one reads up on the company, one finds the person who hires for the team, one collects questions from real interviews.",
    inTitle: "The company",
    input: (r) => <>
      <Reveal on={seen(r, 0, 2)}><Quote>Nimbus — Backend Engineer</Quote></Reveal>
      <Reveal on={seen(r, 1, 2)}><Doc icon={Link2} name="nimbus.com" /></Reveal>
    </>,
    agent: "Researcher · Recruiter Finder · Coach",
    lines: [["Read about Nimbus"], ["Find who hires for this team"], ["Collect real interview questions"], ["Write you a short brief"]],
    outTitle: "Your brief",
    output: (r) => <>
      <Reveal on={seen(r, 0, 3)}><Doc name="420 people · raised money last quarter" /></Reveal>
      <Reveal on={seen(r, 1, 3)}><div className="flex items-center gap-2.5 rounded-xl bg-violet-50 px-3 py-2"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-violet-600 text-[10px] font-semibold text-white">P</span><span className="text-[12.5px] text-violet-900">Priya M. · hires engineers</span></div></Reveal>
      <Reveal on={seen(r, 2, 3)}><Doc name="12 likely questions, with answers" /></Reveal>
    </>,
  },
  {
    num: "03", label: "Tailor", blurb: "The Resume Writer rewrites your lines around the job's words — using only things you've really done — then re-checks the score.",
    inTitle: "A line from your resume",
    input: (r) => <>
      <Reveal on={seen(r, 0, 1)}><p className="rounded-xl bg-[#f4f2ee] px-3 py-2.5 text-[13px] leading-relaxed text-zinc-700">&ldquo;Built features for the web app using Python.&rdquo;</p></Reveal>
      <Reveal on={r >= 1}><p className="text-[11.5px] text-zinc-500">Vague — no tools, no result.</p></Reveal>
    </>,
    agent: "Resume Writer",
    lines: [["Find the job's key words"], ["Match them to your real work"], ["Rewrite the line"], ["Re-check the score"]],
    outTitle: "A stronger line",
    output: (r) => <>
      <p className="min-h-[3.6em] rounded-xl bg-violet-50 px-3 py-2.5 text-[13px] leading-relaxed text-violet-950">
        {typed("“Built REST APIs in FastAPI serving 12k daily requests, packaged with Docker.”", clamp01(r / 0.7))}
        {r > 0 && r < 0.7 && <span className="ml-px inline-block h-[1em] w-px animate-pulse bg-violet-700 align-middle" />}
      </p>
      <Meter value={lerp(58, 82, clamp01((r - 0.5) / 0.5))} from={58} label="Resume score" />
    </>,
  },
  {
    num: "04", label: "Reach & practise", blurb: "The Message Writer drafts your note to Priya, then the Interview Coach runs a voice mock interview and tells you what to fix.",
    inTitle: "Who to write to, and why",
    input: (r) => <>
      <Reveal on={seen(r, 0, 2)}><div className="flex items-center gap-2.5 rounded-xl bg-[#f4f2ee] px-3 py-2"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-violet-600 text-[10px] font-semibold text-white">P</span><span className="text-[12.5px] text-zinc-800">Priya M. · Talent Acquisition</span></div></Reveal>
      <Reveal on={seen(r, 1, 2)}><Doc name="Nimbus is growing fast" note="from the brief" /></Reveal>
    </>,
    agent: "Message Writer · Interview Coach",
    lines: [["Draft an email to Priya"], ["Draft a LinkedIn note"], ["Run a voice mock interview"], ["Tell you what to fix"]],
    outTitle: "Ready to send — and practise",
    output: (r) => <>
      <div className="rounded-xl bg-[#f4f2ee] px-3 py-2 text-[12px] leading-relaxed text-zinc-700">
        <span className="flex items-center gap-1.5 text-[11px] text-zinc-500"><Mail className="h-3 w-3" /> Email draft</span>
        {typed("Hi Priya — I'm applying for the Backend Engineer role. I built APIs serving 12k requests a day…", clamp01(r / 0.6))}
      </div>
      <Reveal on={r > 0.6}><Meter value={lerp(0, 84, clamp01((r - 0.6) / 0.4))} label="Mock interview score" /></Reveal>
    </>,
  },
];

const TRACKS = {
  students: { label: "For students", icon: GraduationCap, steps: STUDENT_STEPS, cta: { href: "/students", label: "Start free — no sign-in" } },
  hr: { label: "For HR teams", icon: BriefcaseBusiness, steps: HR_STEPS, cta: { href: "/hr", label: "Open HR workspace" } },
} as const;
export type TrackKey = keyof typeof TRACKS;

function StepView({ s, q }: { s: Step; q: number }) {
  const p = phases(q);
  return (
    <div className="grid h-full grid-cols-[1fr_44px_1.12fr_44px_1fr] items-stretch">
      <Frame tag="IN" title={s.inTitle} done={p.inp >= 1}>{s.input(p.inp)}</Frame>
      <Flow p={p.c1} />
      <Agent name={s.agent} lines={s.lines} r={p.ag} />
      <Flow p={p.c2} />
      <Frame tag="OUT" title={s.outTitle} done={p.out >= 1}>{s.output(p.out)}</Frame>
    </div>
  );
}

/** One audience's walkthrough. The section pins to the screen; inside step
 * k, scroll progress first plays the step (IN → AI → OUT), holds briefly on
 * the finished result, then glides the track to step k+1. Below md it falls
 * back to a stacked list of finished steps. */
export default function Capabilities({ only, eyebrow, title, cta }: { only: TrackKey; eyebrow: string; title: React.ReactNode; cta?: { href: string; label: string } }) {
  const T = TRACKS[only];
  const steps = T.steps;
  const n = steps.length;
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: ref, offset: ["start start", "end end"] });
  const [t, setT] = useState(0); // 0..n: integer part = step, fraction = progress inside it
  useMotionValueEvent(scrollYProgress, "change", (v) => setT(Math.round(v * n * 500) / 500));

  const active = Math.min(n - 1, Math.floor(t));
  const local = t - active;
  // play over the first 70% of a step, hold, then glide during the last 22%
  const q = clamp01(local / 0.7);
  const glide = active < n - 1 ? clamp01((local - 0.78) / 0.22) : 0;
  const ease = glide * glide * (3 - 2 * glide);
  const pos = active + ease;
  const link = cta ?? T.cta;

  const goTo = (i: number) => {
    const el = ref.current; if (!el) return;
    const top = el.getBoundingClientRect().top + window.scrollY;
    window.scrollTo({ top: top + (i / n) * (el.offsetHeight - window.innerHeight) + 4, behavior: "smooth" });
  };

  return (
    <>
      <div ref={ref} className="relative hidden md:block" style={{ height: `${n * 140 + 100}vh` }}>
        <div className="sticky top-0 flex h-screen flex-col justify-center overflow-hidden pb-6 pt-20 [--gw:min(1120px,88vw)]">
          <div className="mx-auto w-[var(--gw)]">
            <span className="fin-eyebrow"><T.icon className="h-3.5 w-3.5" /> {eyebrow}</span>
            <h2 className="fin-title mt-2 text-[clamp(2rem,3.6vw,3rem)]">{title}</h2>

            <div className="mt-6 flex items-center" role="tablist" aria-label="Steps">
              {steps.map((s, i) => {
                const on = i === active;
                return (
                  <div key={s.num} className={`flex items-center ${i < n - 1 ? "flex-1" : ""}`}>
                    <button type="button" role="tab" aria-selected={on} onClick={() => goTo(i)}
                      className={`flex shrink-0 items-center gap-2 rounded-full px-3.5 py-1.5 text-[13px] transition-colors ${on ? "bg-zinc-900 text-white" : i < active ? "bg-violet-50 text-violet-800 shadow-[inset_0_0_0_1px_rgba(124,92,246,0.3)]" : "bg-white text-zinc-500 shadow-[inset_0_0_0_1px_var(--fin-line-2)] hover:text-zinc-900"}`}>
                      <span className="font-mono text-[10px] opacity-60">{s.num}</span> {s.label}
                    </button>
                    {i < n - 1 && (
                      <div className="mx-2 h-px flex-1 overflow-hidden bg-zinc-300/70">
                        <div className="h-full bg-violet-500" style={{ width: `${(i < active ? 1 : i === active ? glide : 0) * 100}%` }} />
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
            <p key={active} className="fin-rise mt-4 min-h-[2.8em] max-w-3xl text-[14.5px] leading-relaxed text-zinc-600">{steps[active].blurb}</p>
          </div>

          <div className="mt-3 flex gap-6 pl-[calc((100vw-var(--gw))/2)]"
            style={{ transform: `translateX(calc(${-pos} * (var(--gw) + 24px)))` }}>
            {steps.map((s, i) => {
              const dist = Math.abs(pos - i);
              const sq = i < active ? 1 : i === active ? q : 0;
              return (
                <div key={s.num} aria-hidden={i !== active} className="h-[300px] w-[var(--gw)] shrink-0" style={{ opacity: clamp01(1 - dist * 1.1) }}>
                  <StepView s={s} q={sq} />
                </div>
              );
            })}
          </div>

          <div className="mx-auto mt-6 flex w-[var(--gw)] items-center justify-between">
            <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-400">
              <span className="inline-block h-4 w-2.5 rounded-full border border-zinc-300 p-[2px]"><span className="block h-1 w-full animate-bounce rounded-full bg-zinc-400" /></span>
              Scroll to play · step {active + 1} of {n} · sample data
            </span>
            <Link href={link.href} className="fin-pill">{link.label} <ArrowRight className="h-4 w-4" /></Link>
          </div>
        </div>
      </div>

      {/* mobile: finished steps, stacked */}
      <div className="mx-auto max-w-6xl px-6 md:hidden">
        <span className="fin-eyebrow">{eyebrow}</span>
        <h2 className="fin-title mt-2 text-[2.1rem]">{title}</h2>
        <div className="mt-6 space-y-10">
          {steps.map((s) => (
            <div key={s.num}>
              <p className="text-[13px] font-medium text-zinc-900"><span className="font-mono text-[10px] text-violet-600">{s.num}</span> {s.label}</p>
              <p className="mt-1 text-[13px] text-zinc-600">{s.blurb}</p>
              <div className="mt-3 space-y-3">
                <Frame tag="IN" title={s.inTitle} done>{s.input(1)}</Frame>
                <div className="h-[260px]"><Agent name={s.agent} lines={s.lines} r={1} /></div>
                <Frame tag="OUT" title={s.outTitle} done>{s.output(1)}</Frame>
              </div>
            </div>
          ))}
        </div>
        <Link href={link.href} className="fin-pill mt-6">{link.label} <ArrowRight className="h-4 w-4" /></Link>
      </div>
    </>
  );
}
