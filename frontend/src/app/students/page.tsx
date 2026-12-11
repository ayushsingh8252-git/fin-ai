"use client";

import { Suspense, useCallback, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle, Building2, CheckCircle2, ChevronDown, ClipboardList, FileText, KanbanSquare, Link2, Loader2, Mic, Sparkles, Upload,
} from "lucide-react";
import type { EvaluationResult } from "@/app/(products)/screening-agent/_components/types";
import ApplicationsBoard from "./_components/ApplicationsBoard";
import { addMock, useApplications } from "./_components/applications";
import ReportView from "./_components/ReportView";
import { createReport } from "./_components/useReportStream";
import { AudienceSwitch } from "@/components/layout/AudienceSwitch";
import { getApiBaseUrl } from "@/lib/apiConfig";
import { cn } from "@/lib/utils";
import InterviewRoom from "@/app/(products)/screening-agent/_components/InterviewRoom";
import Clouds from "@/components/landing/Clouds";

const API_URL = getApiBaseUrl();
const MAX_RESUME_MB = 10;

type JdMode = "link" | "paste";

interface JobContext {
  role_title: string;
  company_name: string;
  jd_text: string;
  jd_source: "pasted" | "direct" | "tavily_extract";
  company: { name: string; url: string | null; summary: string } | null;
  warnings: string[];
}

const SOURCE_LABEL: Record<JobContext["jd_source"], string> = {
  pasted: "Your pasted text",
  direct: "Read from the job page",
  tavily_extract: "Read from the job page (via web extraction)",
};

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[12px] font-semibold text-zinc-700">
        {label} {hint && <span className="font-normal text-zinc-400">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

const inputCls =
  "w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-violet-400 focus:ring-2 focus:ring-violet-100";

/** useSearchParams needs a Suspense boundary for static rendering. */
export default function StudentsPage() {
  return (
    <Suspense fallback={null}>
      <StudentsPageInner />
    </Suspense>
  );
}

function StudentsPageInner() {
  const [resumeFile, setResumeFile] = useState<File | null>(null);
  const [resumeError, setResumeError] = useState<string | null>(null);
  const [jdMode, setJdMode] = useState<JdMode>("link");
  const [jdUrl, setJdUrl] = useState("");
  const [jdPasted, setJdPasted] = useState("");
  const [companyUrl, setCompanyUrl] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [context, setContext] = useState<JobContext | null>(null);
  const [roleTitle, setRoleTitle] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [jdText, setJdText] = useState("");
  const [showJd, setShowJd] = useState(false);
  const [manualRole, setManualRole] = useState(false);
  // Role as committed (on blur / after reading the job) — the interview card
  // is keyed on it, so it mounts once with the full title instead of after
  // the first typed letter.
  const [committedRole, setCommittedRole] = useState("");
  // Bumped whenever the inputs the interview depends on change, so the
  // interview card remounts with the new resume / role / JD.
  const [contextVersion, setContextVersion] = useState(0);

  const [tab, setTab] = useState<"report" | "interview" | "applications">("report");
  const applications = useApplications();
  const [building, setBuilding] = useState(false);
  const [buildError, setBuildError] = useState<string | null>(null);

  // The open report lives in the URL (/students?report=<id>), so it survives
  // a refresh and the link can be shared.
  const router = useRouter();
  const urlReport = useSearchParams().get("report");
  const reportId = urlReport && /^[a-f0-9]{32}$/.test(urlReport) ? urlReport : null;

  const hasJdInput = jdMode === "link" ? jdUrl.trim().length > 0 : jdPasted.trim().length > 0;
  // Pasted text counts even if "Read job details" wasn't clicked.
  const effectiveJd = jdText || (jdMode === "paste" ? jdPasted.trim() : "");
  const ready = Boolean(resumeFile && committedRole);
  const canBuild = Boolean(resumeFile && committedRole && effectiveJd.length >= 80);

  const buildReport = async () => {
    if (!resumeFile || !canBuild) return;
    setBuilding(true);
    setBuildError(null);
    try {
      const id = await createReport({
        resume: resumeFile,
        roleTitle: committedRole,
        jdText: effectiveJd,
        companyName: companyName.trim(),
        companyUrl: companyUrl.trim() || context?.company?.url || "",
      });
      router.replace(`/students?report=${id}`, { scroll: false });
    } catch (e) {
      setBuildError(e instanceof Error ? e.message : "Couldn't start the report.");
    } finally {
      setBuilding(false);
    }
  };

  const startOver = () => router.replace("/students", { scroll: false });

  // A practice interview taken while a report is open counts toward that job.
  const recordMock = useCallback((ev: EvaluationResult) => {
    if (!reportId) return;
    const stars = (ev.coaching?.per_question ?? []).map((q) => q.star_score).filter((v): v is number => v !== null);
    addMock(reportId, {
      overall: ev.overall_score,
      star: stars.length ? Math.round(stars.reduce((a, b) => a + b, 0) / stars.length) : null,
    });
  }, [reportId]);
  const commitRole = () => {
    const next = roleTitle.trim();
    if (next !== committedRole) {
      setCommittedRole(next);
      setContextVersion((v) => v + 1);
    }
  };

  const onResume = (file: File | undefined) => {
    setResumeError(null);
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setResumeError("Please upload a PDF.");
      return;
    }
    if (file.size > MAX_RESUME_MB * 1024 * 1024) {
      setResumeError(`That file is over ${MAX_RESUME_MB} MB.`);
      return;
    }
    setResumeFile(file);
    setContextVersion((v) => v + 1);
  };

  const readJob = async () => {
    if (!hasJdInput) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_URL}/api/v1/students/job-context`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          jd_url: jdMode === "link" ? jdUrl.trim() : undefined,
          jd_text: jdMode === "paste" ? jdPasted.trim() : undefined,
          company_url: companyUrl.trim() || undefined,
        }),
      });
      if (res.status === 429) throw new Error("You've hit the free limit for now — please try again in a little while.");
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Couldn't read the job details.");
      const ctx = data as JobContext;
      setContext(ctx);
      const role = (ctx.role_title || roleTitle).trim();
      setRoleTitle(role);
      setCommittedRole(role);
      setCompanyName(ctx.company_name || ctx.company?.name || companyName);
      setJdText(ctx.jd_text);
      setContextVersion((v) => v + 1);
      if (ctx.jd_source !== "pasted") setShowJd(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't read the job details.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen overflow-x-clip text-zinc-900">
      <header className="sticky top-3 z-40 px-3">
        <div className="mx-auto flex h-14 max-w-5xl items-center justify-between gap-3 rounded-full bg-[rgba(255,253,249,0.82)] pl-4 pr-2 shadow-[inset_0_0_0_1px_var(--fin-line-2),0_10px_30px_-12px_rgba(58,48,30,0.25)] backdrop-blur-xl">
          <Link href="/" className="flex items-center gap-2">
            <span className="font-serif text-[1.6rem] font-medium leading-none tracking-tight text-zinc-900">Fin AI</span>
          </Link>
          <AudienceSwitch />
        </div>
      </header>

      <section className="fin-sky -mt-[4.25rem] overflow-hidden pb-20 pt-28">
        <Clouds />
        <div className="relative mx-auto max-w-5xl px-4 sm:px-6">
          <div className="fin-glass p-7 md:p-10">
            <span className="mb-4 inline-flex items-center gap-2 rounded-full bg-zinc-900 px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.12em] text-zinc-200 shadow-[0_8px_24px_-10px_rgba(85,54,196,0.6)]">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" /> A team of AI helpers · one report
            </span>
            <span className="fin-eyebrow fin-live flex">For students · free · no sign-in</span>
            <h1 className="fin-title mt-3 text-[clamp(2.3rem,5.5vw,3.9rem)]">
              Get <span className="fin-mark">interview-ready</span> for <em>the job you want.</em>
            </h1>
            <p className="mt-4 max-w-2xl text-[16px] leading-relaxed text-zinc-700">
              Add your resume and the job. Get a full report — resume review, a tailored resume, the recruiter to contact,
              ready-to-send outreach, likely questions, skills to learn and company insights — then rehearse a voice
              interview for that exact role.
            </p>
            <div className="mt-5 flex flex-wrap gap-2 text-[12px] text-zinc-600">
              {["Tailored resume (PDF & Word)", "HR contacts", "3 emails + 3 LinkedIn notes", "Mock interview coaching", "Application tracker"].map((t) => (
                <span key={t} className="inline-flex items-center gap-1 rounded-full bg-white/80 px-3 py-1 shadow-[inset_0_0_0_1px_var(--fin-line)]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-violet-600" /> {t}
                </span>
              ))}
            </div>
          </div>
        </div>
      </section>

      <main className="mx-auto max-w-5xl px-4 pb-14 sm:px-6">
        {/* Step 1 — target job */}
        <section className="fin-card relative z-10 -mt-8 overflow-hidden">
          <div className="flex items-center gap-3 border-b border-zinc-100 px-6 py-4">
            <span className="flex h-7 w-7 items-center justify-center rounded-full bg-zinc-900 font-mono text-[11px] text-white shadow-[inset_0_-2px_0_var(--fin-gold)]">01</span>
            <h2 className="font-serif text-[1.45rem] font-medium leading-none">Your resume and the job</h2>
          </div>

          <div className="grid gap-5 p-5 md:grid-cols-2">
            <div className="space-y-4">
              <Field label="Resume" hint="(PDF)">
                <div className="flex items-center gap-3 rounded-lg border border-dashed border-zinc-300 bg-zinc-50/60 px-3 py-3">
                  <Upload className="h-4 w-4 shrink-0 text-zinc-400" />
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={(e) => onResume(e.target.files?.[0])}
                    className="w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-violet-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-violet-700"
                  />
                </div>
                {resumeFile && <span className="mt-1 block text-[11px] text-emerald-600">{resumeFile.name}</span>}
                {resumeError && <span className="mt-1 block text-[11px] text-red-500">{resumeError}</span>}
              </Field>

              <Field label="Company website" hint="(optional)">
                <div className="relative">
                  <Building2 className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
                  <input
                    value={companyUrl}
                    onChange={(e) => setCompanyUrl(e.target.value)}
                    placeholder="company.com"
                    className={cn(inputCls, "pl-9")}
                  />
                </div>
              </Field>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-[12px] font-semibold text-zinc-700">Job description</span>
                <div className="inline-flex rounded-md border border-zinc-200 bg-zinc-100 p-0.5 text-[11px] font-semibold">
                  {(["link", "paste"] as const).map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setJdMode(m)}
                      className={cn("rounded px-2 py-0.5", jdMode === m ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500")}
                    >
                      {m === "link" ? "Link" : "Paste"}
                    </button>
                  ))}
                </div>
              </div>
              {jdMode === "link" ? (
                <div className="relative">
                  <Link2 className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-zinc-400" />
                  <input
                    value={jdUrl}
                    onChange={(e) => setJdUrl(e.target.value)}
                    placeholder="https://careers.company.com/job/123"
                    className={cn(inputCls, "pl-9")}
                  />
                  <p className="mt-1.5 text-[11px] text-zinc-400">
                    Some job boards (e.g. LinkedIn) block automated reading — if that happens, switch to Paste.
                  </p>
                </div>
              ) : (
                <textarea
                  value={jdPasted}
                  onChange={(e) => setJdPasted(e.target.value)}
                  rows={7}
                  placeholder="Paste the full job description here"
                  className={cn(inputCls, "resize-y")}
                />
              )}

              <button
                type="button"
                onClick={readJob}
                disabled={!hasJdInput || loading}
                className="fin-pill mt-3"
              >
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                {loading ? "Reading the job…" : "Read job details"}
              </button>
            </div>
          </div>

          {error && (
            <div className="mx-5 mb-5 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {error}
            </div>
          )}

          {(context || manualRole) && (
            <div className="border-t border-zinc-100 bg-zinc-50/60 p-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Role">
                  <input
                    value={roleTitle}
                    onChange={(e) => setRoleTitle(e.target.value)}
                    onBlur={commitRole}
                    onKeyDown={(e) => { if (e.key === "Enter") commitRole(); }}
                    placeholder="e.g. Backend Engineer"
                    autoFocus={manualRole && !context}
                    className={inputCls}
                  />
                </Field>
                <Field label="Company">
                  <input value={companyName} onChange={(e) => setCompanyName(e.target.value)} placeholder="Company name" className={inputCls} />
                </Field>
              </div>
              {context?.company?.summary && <p className="mt-3 text-xs text-zinc-600">{context.company.summary}</p>}
              {context && (
                <div className="mt-3">
                  <button
                    type="button"
                    onClick={() => setShowJd((v) => !v)}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-zinc-600 hover:text-zinc-900"
                  >
                    <FileText className="h-3.5 w-3.5" /> Job description · {SOURCE_LABEL[context.jd_source]}
                    <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", showJd && "rotate-180")} />
                  </button>
                  {showJd && (
                    <>
                      <textarea
                        value={jdText}
                        onChange={(e) => setJdText(e.target.value)}
                        onBlur={() => setContextVersion((v) => v + 1)}
                        rows={8}
                        className={cn(inputCls, "mt-2 resize-y text-xs leading-relaxed")}
                      />
                      <p className="mt-1 text-[11px] text-zinc-400">Check it&rsquo;s the right job — you can edit it.</p>
                    </>
                  )}
                </div>
              )}
              {context?.warnings.map((w) => (
                <p key={w} className="mt-2 flex items-start gap-1.5 text-[11px] text-amber-700">
                  <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" /> {w}
                </p>
              ))}
            </div>
          )}

          {!context && !manualRole && (
            <div className="border-t border-zinc-100 px-5 py-3">
              <button
                type="button"
                onClick={() => setManualRole(true)}
                className="text-[11px] font-medium text-zinc-500 underline-offset-2 hover:text-zinc-800 hover:underline"
              >
                No job description? Just type the role instead
              </button>
            </div>
          )}
        </section>

        {/* Step 2 — report / mock interview */}
        <section className="mt-6">
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <span className={cn(
              "flex h-7 w-7 items-center justify-center rounded-full font-mono text-[11px] text-white",
              ready || reportId ? "bg-zinc-900 shadow-[inset_0_-2px_0_var(--fin-gold)]" : "bg-zinc-300",
            )}>02</span>
            <div role="tablist" className="fin-tabs">
              {([
                { key: "report", label: "Interview Ready report", icon: ClipboardList },
                { key: "interview", label: "Mock interview", icon: Mic },
                { key: "applications", label: `My applications${applications.length ? ` (${applications.length})` : ""}`, icon: KanbanSquare },
              ] as const).map(({ key, label, icon: Icon }) => (
                <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)} className="fin-tab">
                  <Icon className="h-4 w-4" /> {label}
                </button>
              ))}
            </div>
          </div>

          {tab === "applications" ? (
            <ApplicationsBoard />
          ) : tab === "report" ? (
            reportId ? (
              <div>
                <div className="mb-3 flex justify-end">
                  <button type="button" onClick={startOver} className="text-[12px] font-medium text-zinc-500 hover:text-zinc-900 hover:underline">
                    Start a new report
                  </button>
                </div>
                <ReportView key={reportId} reportId={reportId} />
              </div>
            ) : (
              <div className="fin-card p-8 text-center">
                <p className="font-serif text-[1.7rem] font-medium text-zinc-900">Your report for <em className="text-[var(--fin-accent)]">this job</em></p>
                <p className="mx-auto mt-1 max-w-lg text-xs text-zinc-500">
                  Resume review · tailored resume (PDF &amp; Word) · likely interview questions with answers · resources for
                  missing skills · company insights. Takes about a minute — sections appear as they&rsquo;re ready.
                </p>
                <button type="button" onClick={buildReport} disabled={!canBuild || building}
                  className="fin-pill mt-5 !h-12 !px-7 !text-[15px]">
                  {building ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  {building ? "Starting…" : "Build my report"}
                </button>
                {!canBuild && (
                  <p className="mt-2 text-[11px] text-zinc-400">
                    {!resumeFile ? "Upload your resume" : !committedRole ? "Add the role" : "Add the job description"} in step 1 first.
                  </p>
                )}
                {buildError && <p className="mt-2 text-xs text-red-600">{buildError}</p>}
              </div>
            )
          ) : ready ? (
            <>
              {reportId && (
                <p className="mb-2 text-[11px] text-zinc-500">Your score will be saved to this job in My applications.</p>
              )}
              <InterviewRoom
                key={contextVersion}
                practice
                initialResumeFile={resumeFile}
                initialRoleTitle={committedRole}
                initialJdText={effectiveJd}
                onEvaluated={recordMock}
              />
            </>
          ) : (
            <div className="rounded-2xl border border-dashed border-zinc-300 bg-white px-5 py-8 text-center text-sm text-zinc-500">
              {!resumeFile ? "Upload your resume" : "Add the job (or type the role)"} in step 1 to start a practice interview.
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
