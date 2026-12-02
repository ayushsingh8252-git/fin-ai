import Link from "next/link";
import { ArrowRight, BriefcaseBusiness, Check, GraduationCap } from "lucide-react";

/** Platform Capabilities: both audiences side by side, split by a line —
 * nothing to click to see either. Kept to the four things that matter most
 * per side, because visitors skim. */

const SIDES = [
  {
    num: "01",
    label: "For HR teams",
    icon: BriefcaseBusiness,
    title: <>Run hiring <em>with agents.</em></>,
    points: [
      "AI video and phone interviews that screen candidates for you",
      "Spot forged resumes, salary slips and ID documents",
      "Answers from your policies, with the source cited",
      "Describe any HR task in plain words — the Command Center plans it",
    ],
    cta: { href: "/hr", label: "Open HR workspace" },
    note: "12 modules · free to try",
  },
  {
    num: "02",
    label: "For students & job seekers",
    icon: GraduationCap,
    title: <>Get interview-ready, <em>fast.</em></>,
    points: [
      "A resume tailored to each job — PDF and Word, only your real facts",
      "The recruiter to contact, plus 3 emails and 3 LinkedIn notes",
      "Likely questions from real interview reports, with answers",
      "A voice mock interview with question-by-question coaching",
    ],
    cta: { href: "/students", label: "Start free — no sign-in" },
    note: "Full report in about a minute",
  },
];

export default function Capabilities() {
  return (
    <div className="fin-card mt-12 grid overflow-hidden md:grid-cols-2">
      {SIDES.map(({ num, label, icon: Icon, title, points, cta, note }, i) => (
        <div key={num} className={`p-7 md:p-10 ${i === 1 ? "border-t border-zinc-200/80 md:border-l md:border-t-0" : ""}`}>
          <span className="fin-eyebrow">
            <span className="font-mono text-zinc-400">{num}</span>
            <Icon className="h-3.5 w-3.5 text-blue-600" />
            {label}
          </span>
          <h3 className="fin-title mt-3 text-[clamp(1.9rem,3.2vw,2.5rem)]">{title}</h3>
          <ul className="mt-5 space-y-3">
            {points.map((p) => (
              <li key={p} className="flex items-start gap-2.5 text-[15px] leading-snug text-zinc-700">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-50 text-emerald-700">
                  <Check className="h-3 w-3" />
                </span>
                {p}
              </li>
            ))}
          </ul>
          <div className="mt-7 flex flex-wrap items-center gap-3">
            <Link href={cta.href} className="fin-pill">
              {cta.label} <ArrowRight className="h-4 w-4" />
            </Link>
            <span className="fin-eyebrow fin-live !text-[0.66rem]">{note}</span>
          </div>
        </div>
      ))}
    </div>
  );
}
