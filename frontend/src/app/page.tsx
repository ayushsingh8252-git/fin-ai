"use client";

import { useState } from "react";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, BriefcaseBusiness, GraduationCap, Menu, Radar, X } from "lucide-react";
import { reopenCookieConsent } from "@/components/CookieConsent";
import { AudienceSwitch } from "@/components/layout/AudienceSwitch";
import Capabilities from "@/components/landing/Capabilities";
import CtaBand from "@/components/landing/CtaBand";
import PhoneMockup from "@/components/landing/PhoneMockup";
import AgentMesh from "@/components/landing/AgentMesh";
import Clouds from "@/components/landing/Clouds";

/* Landing page — deliberately short: hero → the step-by-step agent walkthrough →
   the agents talking to each other → closing call to action. Visitors skim,
   so every section carries one idea and one button. */

function LinkedinIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 10.9v8.37H9.25V10.9H6.46M7.86 6.7a1.63 1.63 0 1 0 1.63 1.63A1.63 1.63 0 0 0 7.86 6.7z" />
    </svg>
  );
}

const NAV_LINKS = [
  { label: "Capabilities", href: "#capabilities" },
  { label: "Agents", href: "#web" },
];

function SectionHeader({ badge, title, subtitle }: { badge: string; title: React.ReactNode; subtitle?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <span className="fin-eyebrow">{badge}</span>
      <h2 className="fin-title mt-3 text-[clamp(2.2rem,5vw,3.6rem)]">{title}</h2>
      {subtitle && <p className="mt-3 text-[16px] leading-relaxed text-zinc-600">{subtitle}</p>}
    </div>
  );
}

export default function LandingPage() {
  const [mobileMenu, setMobileMenu] = useState(false);

  // Close the mobile menu first, then scroll — jumping while the panel is
  // still collapsing lands at the wrong position.
  const handleMobileNavClick = (e: React.MouseEvent<HTMLAnchorElement>, href: string) => {
    e.preventDefault();
    setMobileMenu(false);
    window.setTimeout(() => document.getElementById(href.slice(1))?.scrollIntoView({ behavior: "smooth", block: "start" }), 350);
  };

  return (
    <div className="relative min-h-screen overflow-x-clip bg-[var(--fin-bg)] text-zinc-900 selection:bg-blue-500/20">
      {/* ─── NAVIGATION — floating pill ─── */}
      <nav className="fixed left-0 right-0 top-3 z-40 px-3">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between gap-3 rounded-full bg-[rgba(255,253,249,0.82)] pl-5 pr-2 shadow-[inset_0_0_0_1px_var(--fin-line-2),0_10px_30px_-12px_rgba(58,48,30,0.28)] backdrop-blur-xl">
          <Link href="/" className="font-serif text-[1.6rem] font-medium leading-none tracking-tight text-zinc-900">Fin AI</Link>

          <div className="hidden items-center gap-1 lg:flex">
            {NAV_LINKS.map((l) => (
              <a key={l.href} href={l.href} className="rounded-full px-3 py-1.5 text-[13px] font-medium text-zinc-600 transition-colors hover:bg-zinc-100 hover:text-zinc-900">
                {l.label}
              </a>
            ))}
          </div>

          <div className="hidden items-center gap-2 lg:flex">
            <AudienceSwitch />
            <Link href="/students" className="fin-pill !h-10 !px-4 !text-[13px]">
              Try it free <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>

          <button onClick={() => setMobileMenu(!mobileMenu)} className="p-2 text-zinc-700 lg:hidden" aria-label="Menu" aria-expanded={mobileMenu}>
            {mobileMenu ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        <AnimatePresence>
          {mobileMenu && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              className="fin-card relative mx-auto mt-2 max-w-6xl overflow-hidden px-6 pb-5 lg:hidden"
            >
              {NAV_LINKS.map((l) => (
                <a key={l.href} href={l.href} onClick={(e) => handleMobileNavClick(e, l.href)} className="block py-2 text-sm font-medium text-zinc-700 first:pt-4 hover:text-blue-600">
                  {l.label}
                </a>
              ))}
              <div className="mt-2 space-y-1 border-t border-zinc-100 pt-2">
                <Link href="/hr" className="flex items-center gap-2 py-2 text-sm font-semibold text-zinc-800">
                  <BriefcaseBusiness className="h-4 w-4 text-blue-600" /> For HR
                </Link>
                <Link href="/students" className="flex items-center gap-2 py-2 text-sm font-semibold text-zinc-800">
                  <GraduationCap className="h-4 w-4 text-emerald-600" /> For Students
                </Link>
                <Link href="/students" className="fin-pill mt-2 w-full">Try it free</Link>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </nav>

      {/* ─── HERO ─── */}
      <section id="platform" className="fin-sky relative z-10 overflow-hidden pb-24 pt-28 md:pb-36 md:pt-32">
        <Clouds />
        <div className="relative mx-auto grid max-w-6xl items-center gap-10 px-6 lg:grid-cols-[1fr_340px]">
          <div className="fin-glass p-7 md:p-10">
            <span className="mb-4 inline-flex items-center gap-2 rounded-full bg-zinc-900 px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.12em] text-zinc-200 shadow-[0_8px_24px_-10px_rgba(85,54,196,0.6)]">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" /> Multi-agent AI · for students &amp; HR
            </span>
            <p className="text-[clamp(1.05rem,2.2vw,1.4rem)] font-medium leading-snug text-zinc-900">
              The <span className="fin-mark text-[1.15em]">AI copilot</span> for hiring teams and job seekers
            </p>
            <h1 className="fin-title mt-5 text-[clamp(2.6rem,6vw,4.4rem)]">
              Hire smarter.
              <br />
              Get hired <em>faster.</em>
            </h1>
            <p className="mt-5 max-w-lg text-[16px] leading-relaxed text-zinc-700">
              Students get a tailored resume, the right recruiter and a coached mock interview for the exact job. HR teams get
              agents that screen, call and verify candidates.
            </p>
            <div className="mt-7 flex flex-wrap items-center gap-3">
              <Link href="/students" className="fin-pill !h-12 !px-6 !text-[15px]">
                <GraduationCap className="h-4 w-4" /> I&rsquo;m job hunting
              </Link>
              <Link href="/hr" className="fin-pill !h-12 !px-6 !text-[15px]">
                <BriefcaseBusiness className="h-4 w-4" /> I&rsquo;m hiring
              </Link>
              <Link href="/command-center" className="fin-pill-light !h-12 !px-5 !text-[15px]">
                <Radar className="h-4 w-4 text-zinc-500" /> Command Center
              </Link>
            </div>
            <div className="mt-7 grid grid-cols-3 overflow-hidden rounded-2xl bg-white/80 shadow-[inset_0_0_0_1px_var(--fin-line)]">
              {[
                ["~1 min", "to a full job report"],
                ["8", "report sections"],
                ["0", "sign-ups needed"],
              ].map(([value, label], i) => (
                <div key={label} className={`px-4 py-3 ${i > 0 ? "border-l border-zinc-200/70" : ""}`}>
                  <span className="fin-eyebrow fin-live !text-[0.6rem]">Free</span>
                  <p className="font-serif text-[1.7rem] leading-tight text-zinc-900">{value}</p>
                  <p className="text-[11px] text-zinc-500">{label}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="hidden lg:block">
            <PhoneMockup />
          </div>
        </div>
      </section>

      {/* ─── CAPABILITIES — two pinned, scroll-driven walkthroughs: HR first, then students ─── */}
      <section id="capabilities" className="relative z-10 py-16 md:py-0">
        <Capabilities only="hr" eyebrow="Platform Capabilities · For HR teams" title={<>From one line <em>to a shortlist.</em></>} />
        <div className="mx-auto hidden h-[45vh] max-w-6xl flex-col items-center justify-center px-6 text-center md:flex">
          <span className="fin-eyebrow">That&rsquo;s hiring. Now the other side.</span>
          <p className="fin-title mt-3 text-[clamp(2rem,4vw,3rem)]">And for <em>students&hellip;</em></p>
          <span className="mt-4 h-10 w-px bg-gradient-to-b from-violet-500 to-transparent" />
        </div>
        <div className="h-16 md:hidden" />
        <Capabilities only="students" eyebrow="For students & job seekers" title={<>From job link <em>to interview-ready.</em></>} />
      </section>

      {/* ─── ON THE BIG SCREEN ─── */}
      <section id="web" className="relative z-10 pb-24 pt-8">
        <div className="mx-auto max-w-7xl px-6">
          <SectionHeader
            badge="Under the hood"
            title={<>Meet your <em>AI team.</em></>}
            subtitle="Behind every click is a small team of AI helpers. Each does one job, then hands its work on — watch them build the result live."
          />
          <div className="mt-10">
            <AgentMesh />
          </div>
        </div>
      </section>


      <CtaBand />
      <SiteFooter />
    </div>
  );
}

const FOOTER_LINKS = [
  { label: "For Students", href: "/students" },
  { label: "For HR", href: "/hr" },
  { label: "Recruitment", href: "/recruitment" },
  { label: "HR Command Center", href: "/command-center" },
  { label: "Screening Agent", href: "/screening-agent" },
  { label: "Policy RAG", href: "/rag" },
] as const;

function SiteFooter() {
  return (
    <footer className="landing-footer relative isolate overflow-hidden bg-[#09070f] text-[#d6cfea]">
      <div className="mx-auto max-w-6xl px-6 pt-16">
        <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
          <nav className="flex flex-wrap gap-x-6 gap-y-2">
            {FOOTER_LINKS.map((l) => (
              <Link key={l.href} href={l.href} className="text-[14px] text-[#d6cfea] transition-colors hover:text-white">
                {l.label}
              </Link>
            ))}
          </nav>
          <a
            href="https://www.linkedin.com/in/ayush-singh-aiml/"
            target="_blank"
            rel="noreferrer"
            title="Ayush Singh - LinkedIn"
            className="flex h-9 w-9 items-center justify-center rounded-full border border-white/10 bg-white/5 text-[#d6cfea] transition-colors hover:bg-white/10 hover:text-white"
          >
            <LinkedinIcon className="h-4 w-4" />
          </a>
        </div>
      </div>

      <div className="pointer-events-none relative select-none text-center" aria-hidden>
        <div className="landing-footer-word mt-10 pb-[0.12em] font-serif text-[clamp(5rem,19vw,17rem)] leading-[0.86] tracking-[-0.02em]">
          Fin AI
        </div>
      </div>

      <div className="relative mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 border-t border-white/10 px-6 pb-8 pt-6 sm:flex-row">
        <p className="font-mono text-[11px] uppercase tracking-[0.15em] text-[#9a90b8]">© {new Date().getFullYear()} Fin AI</p>
        <button
          onClick={() => reopenCookieConsent()}
          className="font-mono text-[11px] uppercase tracking-[0.15em] text-[#9a90b8] transition-colors hover:text-white"
        >
          Cookie Preferences
        </button>
      </div>
    </footer>
  );
}
