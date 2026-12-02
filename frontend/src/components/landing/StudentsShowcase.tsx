"use client";

import Link from "next/link";
import { ArrowRight, Check, ClipboardList, Globe, KanbanSquare, Mail, Mic, Sparkles, Users, X } from "lucide-react";

/** "For Students" half of the landing Capabilities section. Each card pairs a
 * real feature with a small illustrative preview of its UI — the previews
 * are labelled "Example" and use made-up sample content, never real data. */

function Example() {
  return <span className="fin-eyebrow !text-[0.6rem] !tracking-[0.12em]">Example</span>;
}

function ReportArt() {
  return (
    <div className="rounded-2xl bg-zinc-50 p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]">
      <div className="mb-3 flex items-center justify-between"><Example /><span className="fin-eyebrow fin-live !text-[0.6rem]">8 sections</span></div>
      <div className="flex items-center gap-4">
        {[["78", "Fit"], ["73", "ATS-style"]].map(([v, l]) => (
          <div key={l} className="flex flex-col items-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-full font-serif text-xl font-medium text-emerald-700 shadow-[inset_0_0_0_5px_#d5ecdf]">{v}</div>
            <span className="mt-1 text-[10px] text-zinc-500">{l}</span>
          </div>
        ))}
        <div className="text-center">
          <p className="font-serif text-xl"><span className="text-amber-600">61%</span> <span className="text-zinc-400">→</span> <span className="text-emerald-700">82%</span></p>
          <span className="text-[10px] text-zinc-500">keywords covered</span>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap gap-1">
        {["Python", "FastAPI", "Docker", "SQL"].map((k) => <span key={k} className="inline-flex items-center gap-0.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] text-emerald-700"><Check className="h-2.5 w-2.5" />{k}</span>)}
        {["Kafka", "Go"].map((k) => <span key={k} className="inline-flex items-center gap-0.5 rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] text-zinc-500"><X className="h-2.5 w-2.5" />{k}</span>)}
      </div>
    </div>
  );
}

function InterviewArt() {
  return (
    <div className="rounded-2xl bg-zinc-50 p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]">
      <div className="mb-2"><Example /></div>
      <p className="text-[11px] font-medium text-zinc-800">How did you scale the service?</p>
      <p className="mt-1 border-l-2 border-zinc-300 pl-2 text-[10px] italic text-zinc-500">&ldquo;We added Redis caching and it got faster…&rdquo;</p>
      <p className="mt-2 text-[10px] text-amber-700"><b>Missing:</b> a measurable result</p>
      <div className="mt-2 rounded-lg bg-blue-50 p-2 text-[10px] leading-snug text-zinc-700">
        <b className="text-blue-700">Stronger answer:</b> I added Redis caching to the reports API, cutting response time from [before] to [after]…
      </div>
    </div>
  );
}

function OutreachArt() {
  return (
    <div className="rounded-2xl bg-zinc-50 p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]">
      <div className="mb-2 flex items-center justify-between"><Example /><span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-medium text-emerald-700">High confidence</span></div>
      <p className="text-[11px] font-semibold text-zinc-900">Priya M. <span className="font-normal text-zinc-500">· Talent Acquisition</span></p>
      <p className="text-[10px] text-zinc-500">priya.m@company.com <span className="ml-1 rounded-full bg-amber-50 px-1.5 text-amber-700">Guessed</span></p>
      <div className="mt-2 rounded-lg bg-white p-2 text-[10px] leading-snug text-zinc-700 shadow-[inset_0_0_0_1px_var(--fin-line)]">
        Hi Priya, I&rsquo;m applying for the Backend Engineer role — at my internship I built REST APIs serving…
      </div>
      <div className="mt-2 flex gap-1 text-[9px] font-medium">
        {["Short & direct", "Value-first", "Warm & curious"].map((s, i) => (
          <span key={s} className={i === 0 ? "rounded-full bg-zinc-900 px-2 py-0.5 text-white" : "rounded-full bg-white px-2 py-0.5 text-zinc-600 shadow-[inset_0_0_0_1px_var(--fin-line-2)]"}>{s}</span>
        ))}
      </div>
    </div>
  );
}

function TrackerArt() {
  const cols: [string, string[]][] = [["Applied", ["Backend · Acme"]], ["HR contacted", ["SDE · Nimbus", "ML · Orbit"]], ["Interview", ["Data · Lumen"]]];
  return (
    <div className="rounded-2xl bg-zinc-50 p-3 shadow-[inset_0_0_0_1px_var(--fin-line)]">
      <div className="mb-2 px-1"><Example /></div>
      <div className="grid grid-cols-3 gap-1.5">
        {cols.map(([c, cards]) => (
          <div key={c} className="rounded-lg bg-zinc-100 p-1.5">
            <p className="mb-1 text-[9px] font-semibold uppercase tracking-wide text-zinc-500">{c}</p>
            {cards.map((x) => <p key={x} className="mb-1 rounded-md bg-white px-1.5 py-1 text-[9px] text-zinc-700 shadow-sm">{x}</p>)}
          </div>
        ))}
      </div>
    </div>
  );
}

const FEATURES = [
  {
    icon: ClipboardList, label: "Interview Ready report", art: ReportArt,
    title: <>A full report for <em>one job</em>, in seconds.</>,
    points: ["Resume review with an ATS-style score", "Tailored resume — PDF & Word, only your real facts", "Likely interview questions from real interview reports", "Courses to close skill gaps, plus company insights"],
  },
  {
    icon: Mic, label: "Mock interview", art: InterviewArt,
    title: <>Practice out loud. Get <em>coached</em>.</>,
    points: ["Voice interview built around the job description", "Question-by-question feedback and STAR scores", "A stronger answer built only from what you said", "Exactly which questions to practise next"],
  },
  {
    icon: Users, label: "HR contacts & outreach", art: OutreachArt,
    title: <>Find the recruiter. <em>Say the right thing.</em></>,
    points: ["Recruiters & hiring managers from public LinkedIn results", "Confidence on every contact — guesses are labelled", "3 emails + 3 LinkedIn notes in different tones", "Copy, send yourself, and log it in one click"],
  },
  {
    icon: KanbanSquare, label: "My applications", art: TrackerArt,
    title: <>Every application, <em>tracked</em>.</>,
    points: ["Saved → Applied → HR contacted → Interview", "Outreach log with replies", "Mock interview scores per job", "No account needed — kept in your browser"],
  },
];

export default function StudentsShowcase() {
  return (
    <div className="space-y-6">
      <div className="fin-card grid gap-8 p-7 md:grid-cols-[1.1fr_1fr] md:p-10">
        <div>
          <span className="fin-eyebrow fin-live">Free · no sign-in</span>
          <h3 className="fin-title mt-3 text-[clamp(1.8rem,3.4vw,2.6rem)]">
            From job post to <em>interview-ready.</em>
          </h3>
          <p className="mt-3 max-w-[46ch] text-[15px] leading-relaxed text-zinc-600">
            Upload your resume, paste the job link — Fin AI reviews your fit, rewrites your resume for that role, finds the
            recruiter, drafts your outreach and rehearses the interview with you.
          </p>
          <div className="mt-6 flex flex-wrap gap-2.5">
            <Link href="/students" className="fin-pill">Start for free <ArrowRight className="h-4 w-4" /></Link>
            <Link href="/students" className="fin-pill-light"><Mic className="h-4 w-4" /> Try a mock interview</Link>
          </div>
        </div>
        <ol className="grid grid-cols-2 gap-2.5 self-center">
          {[["01", "Add resume + job", Sparkles], ["02", "Get your report", ClipboardList], ["03", "Reach the recruiter", Mail], ["04", "Rehearse & track", Globe]].map(([n, t, Icon]) => {
            const I = Icon as typeof Sparkles;
            return (
              <li key={n as string} className="rounded-2xl bg-zinc-50 p-4 shadow-[inset_0_0_0_1px_var(--fin-line)]">
                <span className="font-mono text-[11px] text-zinc-400">{n as string}</span>
                <I className="mt-2 h-4 w-4 text-blue-600" />
                <p className="mt-1.5 text-[13px] font-medium text-zinc-800">{t as string}</p>
              </li>
            );
          })}
        </ol>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        {FEATURES.map(({ icon: Icon, label, title, points, art: Art }) => (
          <article key={label} className="fin-card flex flex-col p-7">
            <span className="fin-eyebrow"><Icon className="h-3.5 w-3.5 text-blue-600" />{label}</span>
            <h4 className="fin-title mt-3 text-[1.7rem]">{title}</h4>
            <ul className="mt-4 space-y-1.5">
              {points.map((p) => (
                <li key={p} className="flex items-start gap-2 text-[14px] text-zinc-600">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />{p}
                </li>
              ))}
            </ul>
            <div className="mt-6 flex-1"><Art /></div>
          </article>
        ))}
      </div>
    </div>
  );
}
