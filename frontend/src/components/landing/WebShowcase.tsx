"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, Copy, Mail, X } from "lucide-react";

/** "On the big screen": a browser window that auto-plays the four steps of
 * the Students flow with staggered card animations. Sample content only. */

const STEPS = [
  { key: "report", num: "01", label: "Report" },
  { key: "contacts", num: "02", label: "Contacts" },
  { key: "outreach", num: "03", label: "Outreach" },
  { key: "track", num: "04", label: "Track" },
] as const;
type StepKey = (typeof STEPS)[number]["key"];

const STEP_MS = 5000;
const d = (s: number) => ({ "--d": s } as React.CSSProperties);

function Ring({ value, label, delay }: { value: number; label: string; delay: number }) {
  const r = 26;
  const len = 2 * Math.PI * r;
  return (
    <div className="fin-rise flex flex-col items-center" style={d(delay)}>
      <svg width="64" height="64" className="-rotate-90">
        <circle cx="32" cy="32" r={r} fill="none" stroke="#efeae0" strokeWidth="6" />
        <circle cx="32" cy="32" r={r} fill="none" stroke="#2f7a55" strokeWidth="6" strokeLinecap="round"
          strokeDasharray={len} strokeDashoffset={len - (value / 100) * len}
          className="fin-ring" style={{ ...d(delay + 0.1), "--ring-len": len } as React.CSSProperties} />
      </svg>
      <span className="-mt-[44px] mb-[22px] font-serif text-lg text-emerald-800">{value}</span>
      <span className="text-[10px] text-zinc-500">{label}</span>
    </div>
  );
}

function ReportStep() {
  return (
    <div className="grid gap-3 md:grid-cols-[1fr_1.2fr]">
      <div className="fin-rise rounded-2xl bg-white p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]" style={d(0)}>
        <p className="fin-eyebrow fin-live !text-[0.6rem]">Interview Ready report</p>
        <p className="mt-1 font-serif text-lg">Backend Engineer · Nimbus</p>
        <div className="mt-3 flex items-center gap-5">
          <Ring value={78} label="Fit" delay={0.2} />
          <Ring value={73} label="ATS-style" delay={0.35} />
          <div className="fin-rise text-center" style={d(0.5)}>
            <p className="font-serif text-xl"><span className="text-amber-600">61%</span> → <span className="text-emerald-700">82%</span></p>
            <span className="text-[10px] text-zinc-500">keywords</span>
          </div>
        </div>
      </div>
      <div className="space-y-2">
        {[
          ["Tailored resume ready", "v1 · PDF & Word · 15 lines from your resume", 0.6],
          ["Top fix before you apply", "Add a measurable result to your internship", 0.85],
          ["12 likely questions", "8 seen in real interview reports", 1.1],
        ].map(([t, s, delay]) => (
          <div key={t as string} className="fin-rise flex items-center gap-3 rounded-2xl bg-white px-4 py-3 shadow-[inset_0_0_0_1px_var(--fin-line)]" style={d(delay as number)}>
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-50 text-emerald-700"><Check className="h-3.5 w-3.5" /></span>
            <div><p className="text-[13px] font-medium text-zinc-900">{t}</p><p className="text-[11px] text-zinc-500">{s}</p></div>
          </div>
        ))}
        <div className="fin-rise flex flex-wrap gap-1 px-1" style={d(1.35)}>
          {["Python", "FastAPI", "Docker", "SQL"].map((k) => <span key={k} className="inline-flex items-center gap-0.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700"><Check className="h-2.5 w-2.5" />{k}</span>)}
          {["Kafka", "Go"].map((k) => <span key={k} className="inline-flex items-center gap-0.5 rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] text-zinc-500"><X className="h-2.5 w-2.5" />{k}</span>)}
        </div>
      </div>
    </div>
  );
}

function ContactsStep() {
  const rows = [
    ["Priya M.", "Talent Acquisition Manager", "High", 0.1],
    ["Arjun R.", "Senior Technical Recruiter", "High", 0.35],
    ["Neha G.", "HR Business Partner", "Medium", 0.6],
    ["Karan S.", "Engineering Manager", "Medium", 0.85],
  ] as const;
  return (
    <div className="space-y-2">
      {rows.map(([n, t, c, delay]) => (
        <div key={n} className="fin-rise flex items-center gap-3 rounded-2xl bg-white px-4 py-3 shadow-[inset_0_0_0_1px_var(--fin-line)]" style={d(delay)}>
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-900 font-serif text-sm text-white">{n[0]}</span>
          <div className="min-w-0 flex-1"><p className="text-[13px] font-semibold text-zinc-900">{n}</p><p className="truncate text-[11px] text-zinc-500">{t} · Nimbus</p></div>
          <span className="hidden text-[11px] text-zinc-500 sm:inline">{n.split(" ")[0].toLowerCase()}@nimbus.com <span className="rounded-full bg-amber-50 px-1.5 text-amber-700">Guessed</span></span>
          <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${c === "High" ? "bg-emerald-50 text-emerald-700" : "bg-amber-50 text-amber-700"}`}>{c}</span>
        </div>
      ))}
      <p className="fin-rise px-1 text-[11px] text-zinc-500" style={d(1.1)}>Company phone and published careers@ address included · personal numbers never shown</p>
    </div>
  );
}

function OutreachStep() {
  return (
    <div className="grid gap-3 md:grid-cols-[1.3fr_1fr]">
      <div className="fin-rise rounded-2xl bg-white p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]" style={d(0)}>
        <div className="flex items-center justify-between"><p className="fin-eyebrow !text-[0.6rem]"><Mail className="h-3 w-3" /> Email · Short &amp; direct</p><Copy className="h-3.5 w-3.5 text-zinc-400" /></div>
        <p className="mt-2 text-[12px] text-zinc-500">Subject: <b className="text-zinc-800">Backend Engineer role — quick note</b></p>
        <p className="fin-rise mt-2 text-[12px] leading-relaxed text-zinc-700" style={d(0.4)}>Hi Priya,</p>
        <p className="fin-rise text-[12px] leading-relaxed text-zinc-700" style={d(0.8)}>I&rsquo;m applying for the Backend Engineer role. At my internship I built REST APIs with FastAPI serving 12,000 daily requests…</p>
        <p className="fin-rise fin-caret mt-2 text-[12px] text-zinc-700" style={d(1.2)}>Best regards, Riya</p>
      </div>
      <div className="space-y-2">
        {[["Value-first", 0.5], ["Warm & curious", 0.75], ["3 LinkedIn notes · under 300 chars", 1.0]].map(([t, delay]) => (
          <div key={t as string} className="fin-rise rounded-2xl bg-white px-4 py-3 text-[12px] text-zinc-700 shadow-[inset_0_0_0_1px_var(--fin-line)]" style={d(delay as number)}>{t}</div>
        ))}
        <div className="fin-rise flex items-center justify-center gap-1.5 rounded-full bg-zinc-900 px-4 py-2 text-[12px] font-medium text-white shadow-[inset_0_-2px_0_var(--fin-gold)]" style={d(1.3)}>
          <Check className="h-3.5 w-3.5" /> Mark as sent
        </div>
      </div>
    </div>
  );
}

function TrackStep() {
  const cols: [string, [string, number][]][] = [
    ["Applied", [["Data Analyst · Lumen", 0.1]]],
    ["HR contacted", [["Backend · Nimbus", 0.3], ["ML Intern · Orbit", 0.5]]],
    ["Interview", [["SDE · Acme", 0.7]]],
    ["Selected", [["Frontend · Kite", 0.95]]],
  ];
  return (
    <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
      {cols.map(([c, cards]) => (
        <div key={c} className="rounded-2xl bg-zinc-100/80 p-2.5">
          <p className="mb-2 px-1 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">{c}</p>
          {cards.map(([x, delay]) => (
            <div key={x} className="fin-rise mb-2 rounded-xl bg-white p-2.5 shadow-sm" style={d(delay)}>
              <p className="text-[12px] font-medium text-zinc-800">{x}</p>
              <p className="text-[10px] text-zinc-500">✉ 2 sent · mock 84%</p>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

const VIEWS: Record<StepKey, () => React.ReactElement> = {
  report: ReportStep, contacts: ContactsStep, outreach: OutreachStep, track: TrackStep,
};

export default function WebShowcase() {
  const [step, setStep] = useState<StepKey>("report");
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused) return;
    const id = window.setInterval(() => {
      setStep((s) => STEPS[(STEPS.findIndex((x) => x.key === s) + 1) % STEPS.length].key);
    }, STEP_MS);
    return () => window.clearInterval(id);
  }, [paused]);
  const View = VIEWS[step];

  return (
    <div>
      <div className="flex justify-center">
        <div role="tablist" aria-label="Product walkthrough" className="fin-tabs justify-center">
          {STEPS.map((s) => (
            <button key={s.key} type="button" role="tab" aria-selected={step === s.key}
              onClick={() => { setStep(s.key); setPaused(true); }} className="fin-tab">
              <small>{s.num}</small> {s.label}
            </button>
          ))}
        </div>
      </div>

      <div className="fin-card mx-auto mt-6 max-w-5xl overflow-hidden" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
        <div className="flex items-center gap-2 border-b border-zinc-200/70 bg-zinc-50 px-4 py-2.5">
          <span className="h-2.5 w-2.5 rounded-full bg-[#f2766b]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#f5c25b]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#69c26b]" />
          <span className="ml-3 flex-1 truncate rounded-full bg-white px-3 py-1 text-center font-mono text-[11px] text-zinc-500 shadow-[inset_0_0_0_1px_var(--fin-line)]">
            finaii.duckdns.org/students
          </span>
        </div>
        <div className="grid min-h-[330px] md:grid-cols-[200px_1fr]">
          <aside className="hidden border-r border-zinc-200/70 bg-zinc-50/70 p-4 md:block">
            <p className="font-serif text-lg">Fin AI</p>
            <ul className="mt-4 space-y-1 text-[12px]">
              {STEPS.map((s) => (
                <li key={s.key} className={`rounded-lg px-2.5 py-1.5 ${step === s.key ? "bg-zinc-900 text-white" : "text-zinc-600"}`}>{s.label}</li>
              ))}
            </ul>
            <div className="mt-6 rounded-xl bg-white p-3 text-[11px] text-zinc-600 shadow-[inset_0_0_0_1px_var(--fin-line)]">
              <p className="fin-eyebrow fin-live !text-[0.58rem]">Free</p>
              No sign-in. Reports kept 7 days.
            </div>
          </aside>
          <div key={step} className="p-5">
            <View />
          </div>
        </div>
      </div>
      <div className="mt-6 flex justify-center">
        <Link href="/students" className="fin-pill">Try it with your resume <ArrowRight className="h-4 w-4" /></Link>
      </div>
      <p className="mt-2 text-center font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-400">Sample content</p>
    </div>
  );
}
