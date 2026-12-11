"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowRight, BadgeCheck, Building2, Check, FileSearch, FileText, Mail, MessageCircleQuestion, PenLine, PhoneCall,
  Scale, ShieldAlert, Sparkles, Trophy, UserSearch, Users,
} from "lucide-react";

/** "Under the hood", in plain English: each pipeline shown as a small team of
 * AI helpers. A helper lights up while it works and says what it's doing in
 * everyday words; when it finishes, its work flows (animated beam) into the
 * result on the right, which builds up piece by piece. Both teams play at the
 * same time, side by side. Order and overlap follow the real pipelines
 * (students: services/students/pipeline.py; HR: post → read → rank → check ∥
 * interview → decide). Sample run, sped up. */

type Helper = {
  name: string; icon: React.ElementType; start: number; end: number;
  doing: string; did: string; out: React.ReactNode;
};
type Team = {
  key: string; who: string; title: string; unit: "sec" | "min"; total: number;
  resultTitle: string; resultSub: string; finale: string; href: string; cta: string;
  hue: string; helpers: Helper[];
};

/* ── little visuals that land in the result card ─────────────── */
const Bar = ({ from, to, label }: { from: number; to: number; label: string }) => (
  <div className="mt-1.5">
    <div className="flex justify-between text-[10px] text-zinc-500"><span>{label}</span><span className="font-medium text-zinc-900">{from}% → {to}%</span></div>
    <div className="relative mt-1 h-1.5 overflow-hidden rounded-full bg-zinc-200">
      <div className="absolute inset-y-0 left-0 rounded-full bg-zinc-400" style={{ width: `${from}%` }} />
      <motion.div className="absolute inset-y-0 left-0 rounded-full bg-gradient-to-r from-[#7a5ae4] to-[#5536c4]" initial={{ width: `${from}%` }} animate={{ width: `${to}%` }} transition={{ duration: 1.2, delay: 0.3 }} />
    </div>
  </div>
);
const Chips = ({ items, tone = "violet" }: { items: string[]; tone?: "violet" | "red" | "green" }) => (
  <div className="mt-1.5 flex flex-wrap gap-1">
    {items.map((t, i) => (
      <motion.span key={t} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.15 + i * 0.08 }}
        className={`rounded-full px-2 py-0.5 text-[10px] ${tone === "red" ? "bg-[#f8e9e4] text-[#a3412c]" : tone === "green" ? "bg-[#e7f1ea] text-[var(--fin-ok)]" : "bg-[var(--fin-accent-soft)] text-[var(--fin-accent)]"}`}>{t}</motion.span>
    ))}
  </div>
);
const Faces = ({ names, flag }: { names: string[]; flag?: number }) => (
  <div className="mt-1.5 flex -space-x-1.5">
    {names.map((n, i) => (
      <motion.span key={n} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 + i * 0.07 }}
        className={`flex h-6 w-6 items-center justify-center rounded-full border-2 border-white text-[9px] font-semibold text-white ${i === flag ? "bg-[#a3412c]" : ["bg-[#5536c4]", "bg-[#23201b]", "bg-[#7a5ae4]", "bg-[#4e4a41]", "bg-[#8d8577]"][i % 5]}`}>{n}</motion.span>
    ))}
  </div>
);

const TEAMS: Team[] = [
  {
    key: "students", who: "For students", title: "Getting you ready for one job", unit: "sec", total: 54,
    resultTitle: "Your report", resultSub: "Backend Engineer · Nimbus", finale: "Report ready in under a minute",
    href: "/students", cta: "Try it with your resume", hue: "from-[#7a5ae4] to-[#5536c4]",
    helpers: [
      { name: "Job Reader", icon: FileSearch, start: 1.5, end: 9, doing: "Reading the job post…", did: "This job wants 14 skills. You have 12.",
        out: <><b>Skills match</b><Chips items={["Python", "FastAPI", "Docker", "SQL"]} /><Chips items={["missing: Kafka", "missing: Go"]} tone="red" /></> },
      { name: "Company Researcher", icon: Building2, start: 1.5, end: 22, doing: "Looking up Nimbus online…", did: "420 people. Raised money last quarter.",
        out: <><b>About the company</b><p className="mt-0.5 text-[10.5px] text-zinc-500">420 people · growing fast · building payment infrastructure</p></> },
      { name: "Recruiter Finder", icon: UserSearch, start: 1.5, end: 26, doing: "Finding who hires for this team…", did: "Found Priya — she hires engineers.",
        out: <><b>Who to contact</b><div className="mt-1 flex items-center gap-2"><Faces names={["P"]} /><span className="text-[10.5px] text-zinc-600">Priya M. · Talent Acquisition</span></div></> },
      { name: "Question Coach", icon: MessageCircleQuestion, start: 1.5, end: 30, doing: "Reading real interview stories…", did: "12 questions they're likely to ask you.",
        out: <><b>Likely questions</b><p className="mt-0.5 text-[10.5px] text-zinc-500">&ldquo;Design a rate limiter&rdquo; · &ldquo;Why FastAPI?&rdquo; · +10</p></> },
      { name: "Resume Writer", icon: PenLine, start: 9, end: 41, doing: "Rewriting your resume for this job…", did: "Better fit, and only your real experience.",
        out: <><b>Tailored resume</b><Bar from={58} to={82} label="Match with the job" /></> },
      { name: "Message Writer", icon: Mail, start: 26, end: 50, doing: "Writing your note to Priya…", did: "3 emails + 3 LinkedIn notes, ready to send.",
        out: <><b>Messages to send</b><p className="mt-0.5 text-[10.5px] text-zinc-500">&ldquo;Hi Priya — I&rsquo;m applying for the Backend Engineer role…&rdquo;</p></> },
    ],
  },
  {
    key: "hr", who: "For HR teams", title: "Hiring one backend engineer", unit: "min", total: 54,
    resultTitle: "Your shortlist", resultSub: "Backend Engineer · 142 applicants", finale: "4 people worth meeting — reasons for each",
    href: "/hr", cta: "Open the HR workspace", hue: "from-[#7a5ae4] to-[#5536c4]",
    helpers: [
      { name: "Job Post Writer", icon: FileText, start: 1.5, end: 4, doing: "Writing the job post…", did: "Job post ready, with 4 must-have skills.",
        out: <><b>Job post</b><Chips items={["Python", "FastAPI", "Kafka", "SQL"]} /></> },
      { name: "Resume Reader", icon: Users, start: 4, end: 12, doing: "Reading all 142 resumes…", did: "Every resume read. Nobody skipped.",
        out: <><b>142 applicants read</b><Faces names={["A", "R", "D", "S", "K", "+"]} /></> },
      { name: "Ranker", icon: Scale, start: 12, end: 16, doing: "Comparing everyone with the job…", did: "Top 12 picked, with a reason for each.",
        out: <><b>Top 12</b><Bar from={0} to={91} label="Best match" /></> },
      { name: "Document Checker", icon: ShieldAlert, start: 16, end: 26, doing: "Checking salary slips and IDs…", did: "Caught 1 fake salary slip.",
        out: <><b className="text-[#a3412c]">1 fake document caught</b><Chips items={["salary slip: numbers don't add up"]} tone="red" /></> },
      { name: "AI Interviewer", icon: PhoneCall, start: 18, end: 46, doing: "Phoning candidates for a first chat…", did: "11 first interviews done and scored.",
        out: <><b>11 phone interviews</b><Chips items={["recorded", "scored", "no cheating heard"]} tone="green" /></> },
      { name: "Decision Helper", icon: Trophy, start: 46, end: 52, doing: "Putting it all together…", did: "Meet these 4. Here's why.",
        out: <><b>Meet these 4</b><Faces names={["A", "M", "J", "T"]} /></> },
    ],
  },
];

const PLAY_MS = 16000;
const HOLD_MS = 4000;
const ROW = 64; // px per helper row (fixed, so the beams line up)
const GAP = 8;

function useClock(active: boolean) {
  const [t, setT] = useState(0);
  const tRef = useRef(0);
  useEffect(() => {
    if (!active) return;
    let raf = 0, last = 0;
    const t0 = performance.now() - tRef.current * PLAY_MS;
    const loop = (now: number) => {
      if (now - last > 33) {
        last = now;
        tRef.current = ((now - t0) % (PLAY_MS + HOLD_MS)) / PLAY_MS;
        setT(tRef.current);
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [active]);
  return t;
}

function TeamPanel({ team, p }: { team: Team; p: number }) {
  const now = Math.min(p, 1) * team.total;
  const finished = p >= 1;
  const H = team.helpers.length * (ROW + GAP) - GAP;
  const state = (h: Helper) => (now >= h.end ? "done" : now >= h.start ? "work" : "wait");
  const working = team.helpers.filter((h) => state(h) === "work").length;
  const doneList = team.helpers.filter((h) => state(h) === "done").sort((a, b) => a.end - b.end);
  const clock = team.unit === "sec" ? `0:${String(Math.floor(now)).padStart(2, "0")}` : `${Math.floor(now)} min`;

  return (
    <div className="relative overflow-hidden rounded-[28px] bg-[#fffdf9] p-5 shadow-[inset_0_0_0_1px_var(--fin-line),0_30px_60px_-34px_rgba(58,48,30,0.35)]">
      {/* soft moving aura */}
      <motion.div aria-hidden className={`pointer-events-none absolute -right-24 -top-24 h-64 w-64 rounded-full bg-gradient-to-br ${team.hue} opacity-[0.12] blur-3xl`}
        animate={{ x: [0, -30, 0], y: [0, 20, 0] }} transition={{ duration: 9, repeat: Infinity, ease: "easeInOut" }} />

      {/* header */}
      <div className="relative flex items-start justify-between gap-4">
        <div>
          <p className="fin-eyebrow !text-[0.62rem]">{team.who}</p>
          <h3 className="mt-1 font-serif text-[1.55rem] leading-tight text-zinc-900">{team.title}</h3>
          <p className="mt-0.5 text-[12.5px] text-zinc-500">
            {finished ? "Done. Everyone handed in their work." : working ? `${working} AI helper${working > 1 ? "s" : ""} working at the same time` : "Getting the team ready…"}
          </p>
        </div>
        <div className="text-right">
          <p className="font-serif text-[2rem] leading-none tabular-nums text-zinc-900">{clock}</p>
          <p className="mt-1 text-[10px] uppercase tracking-wider text-zinc-400">time taken</p>
        </div>
      </div>
      <div className="relative mt-3 h-1 overflow-hidden rounded-full bg-zinc-100">
        <div className={`h-full rounded-full bg-gradient-to-r ${team.hue}`} style={{ width: `${Math.min(p, 1) * 100}%` }} />
      </div>

      <div className="relative mt-5 grid grid-cols-1 gap-4 sm:grid-cols-[1fr_44px_1fr] sm:gap-0">
        {/* helpers */}
        <div className="space-y-2">
          {team.helpers.map((h) => {
            const s = state(h);
            const Icon = h.icon;
            return (
              <div key={h.name} style={{ height: ROW }}
                className={`relative flex items-center gap-3 overflow-hidden rounded-2xl px-3 transition-all duration-500 ${s === "work" ? "bg-white shadow-[inset_0_0_0_1.5px_rgba(85,54,196,0.45),0_10px_30px_-14px_rgba(85,54,196,0.45)]" : s === "done" ? "bg-white/70 shadow-[inset_0_0_0_1px_var(--fin-line)]" : "bg-zinc-50/60 shadow-[inset_0_0_0_1px_var(--fin-line)] opacity-60"}`}>
                {s === "work" && <span aria-hidden className="fin-scan absolute inset-0 overflow-hidden rounded-2xl" />}
                <span className={`relative flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-colors duration-500 ${s === "work" ? `bg-gradient-to-br ${team.hue} text-white` : s === "done" ? "bg-zinc-900 text-white" : "bg-zinc-200 text-zinc-500"}`}>
                  {s === "done" ? <Check className="h-4 w-4" /> : <Icon className="h-4 w-4" />}
                  {s === "work" && <span className="absolute inset-0 animate-ping rounded-xl bg-[#5536c4]/25" />}
                </span>
                <div className="relative min-w-0">
                  <p className="text-[12.5px] font-semibold text-zinc-900">{h.name}</p>
                  <p className={`truncate text-[11.5px] ${s === "work" ? "text-[var(--fin-accent)]" : "text-zinc-500"}`}>
                    {s === "wait" ? "Waiting for its turn" : s === "work" ? <>{h.doing} <span className="fin-typing ml-0.5 inline-flex text-[#7a5ae4]"><span /><span /><span /></span></> : h.did}
                  </p>
                </div>
              </div>
            );
          })}
        </div>

        {/* beams: each helper's work flowing into the result */}
        <svg aria-hidden className="hidden sm:block" width="44" height={H} viewBox={`0 0 44 ${H}`}>
          <defs>
            <linearGradient id={`beam-${team.key}`} x1="0" x2="1"><stop offset="0" stopColor="#7a5ae4" /><stop offset="1" stopColor="#5536c4" /></linearGradient>
          </defs>
          {team.helpers.map((h, i) => {
            const y = i * (ROW + GAP) + ROW / 2;
            const s = state(h);
            const d = `M0 ${y} C 26 ${y}, 18 ${H / 2}, 44 ${H / 2}`;
            return (
              <g key={h.name}>
                <path d={d} fill="none" stroke={s === "wait" ? "rgba(35,32,27,0.08)" : `url(#beam-${team.key})`} strokeWidth={s === "work" ? 2 : 1.2}
                  className={s === "work" ? "fin-dash" : ""} opacity={s === "done" ? 0.55 : 1} />
                {s === "work" && (
                  <circle r="3" fill="#5536c4">
                    <animateMotion dur="1.1s" repeatCount="indefinite" path={d} />
                  </circle>
                )}
              </g>
            );
          })}
        </svg>

        {/* result building up */}
        <div className="relative flex flex-col rounded-2xl bg-white p-3.5 shadow-[inset_0_0_0_1px_var(--fin-line),0_16px_40px_-24px_rgba(58,48,30,0.35)]" style={{ minHeight: H }}>
          <div className="flex items-center justify-between border-b border-dashed border-zinc-200 pb-2">
            <div>
              <p className="flex items-center gap-1.5 text-[12.5px] font-semibold text-zinc-900"><Sparkles className="h-3.5 w-3.5 text-[var(--fin-accent)]" /> {team.resultTitle}</p>
              <p className="text-[10.5px] text-zinc-500">{team.resultSub}</p>
            </div>
            <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-[10px] tabular-nums text-zinc-600">{doneList.length}/{team.helpers.length}</span>
          </div>
          <div className="mt-2 flex-1 space-y-2 text-[11.5px] text-zinc-800">
            <AnimatePresence initial={false}>
              {doneList.map((h) => (
                <motion.div key={h.name} layout initial={{ opacity: 0, x: -18, scale: 0.96 }} animate={{ opacity: 1, x: 0, scale: 1 }} exit={{ opacity: 0 }}
                  transition={{ type: "spring", stiffness: 260, damping: 24 }}
                  className="relative rounded-xl bg-[#f7f5f0] px-2.5 py-2">
                  <motion.span aria-hidden className="pointer-events-none absolute inset-0 rounded-xl shadow-[0_0_0_2px_rgba(85,54,196,0.5),0_0_22px_rgba(85,54,196,0.3)]"
                    initial={{ opacity: 1 }} animate={{ opacity: 0 }} transition={{ duration: 1.2 }} />
                  {h.out}
                </motion.div>
              ))}
            </AnimatePresence>
            {doneList.length === 0 && (
              <div className="flex h-full min-h-[120px] items-center justify-center text-center text-[11.5px] text-zinc-400">
                Empty for now —<br />the team&rsquo;s work lands here.
              </div>
            )}
          </div>
          <AnimatePresence>
            {finished && (
              <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                className="mt-3 flex items-center gap-2 rounded-xl bg-[var(--fin-ink)] px-3 py-2 text-[12px] font-medium text-[#fffdf9] shadow-[inset_0_-2px_0_var(--fin-gold)]">
                <BadgeCheck className="h-4 w-4" /> {team.finale}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </div>

      <div className="relative mt-4 flex justify-end">
        <Link href={team.href} className="inline-flex items-center gap-1.5 text-[13px] font-medium text-zinc-900 hover:text-[var(--fin-accent)]">
          {team.cta} <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
    </div>
  );
}

export default function AgentMesh() {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const el = ref.current; if (!el) return;
    const io = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), { threshold: 0.2 });
    io.observe(el); return () => io.disconnect();
  }, []);
  const p = useClock(visible);

  return (
    <div ref={ref}>
      <div className="grid gap-6 xl:grid-cols-2">
        {[...TEAMS].reverse().map((t) => <TeamPanel key={t.key} team={t} p={p} />)}
      </div>
      <p className="mt-5 text-center font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-400">Sample run · sped up · the order is how the real system works</p>
    </div>
  );
}
