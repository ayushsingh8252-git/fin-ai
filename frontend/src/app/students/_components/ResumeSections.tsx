"use client";

import { useState } from "react";
import { ArrowRight, Check, CheckCircle2, Download, Loader2, RefreshCw, ShieldCheck, X, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Coverage, ResumeContent, ReviewSection, TailoredSection } from "./types";
import { Chip, Label, ScoreRing, scoreTone } from "./ui";
import { resumeDownloadUrl } from "./useReportStream";

function KeywordRow({ title, cov }: { title: string; cov?: Coverage }) {
  if (!cov || (cov.matched.length === 0 && cov.missing.length === 0)) return null;
  return (
    <div>
      <Label>{title} · {cov.percent ?? "—"}% on your resume</Label>
      <div className="flex flex-wrap gap-1.5">
        {cov.matched.map((k) => <Chip key={`m-${k}`} tone="green"><Check className="h-3 w-3" />{k}</Chip>)}
        {cov.missing.map((k) => <Chip key={`x-${k}`}><X className="h-3 w-3" />{k}</Chip>)}
      </div>
    </div>
  );
}

function Quote({ text }: { text: string }) {
  if (!text) return null;
  return <p className="mt-0.5 border-l-2 border-zinc-200 pl-2 text-[11px] italic text-zinc-500">&ldquo;{text}&rdquo;</p>;
}

/** Section F. */
export function ReviewBody({ data }: { data: ReviewSection }) {
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start gap-6">
        <ScoreRing value={data.fit_score} label="Fit for this job" />
        <ScoreRing value={data.ats_score} label="ATS-style check" />
        <div className="min-w-[220px] flex-1">
          <p className="text-sm text-zinc-700">{data.summary}</p>
          {data.fit_reasons.length > 0 && (
            <ul className="mt-2 space-y-0.5">
              {data.fit_reasons.map((r) => <li key={r} className="text-xs text-zinc-500">• {r}</li>)}
            </ul>
          )}
        </div>
      </div>

      <div className="space-y-3">
        <KeywordRow title="Must-have keywords" cov={data.keywords?.must_have} />
        <KeywordRow title="Nice-to-have keywords" cov={data.keywords?.nice_to_have} />
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <Label className="text-emerald-600">Strengths for this job</Label>
          <ul className="space-y-2">
            {data.pros.map((p) => (
              <li key={p.point} className="text-xs text-zinc-700">
                <span className="flex items-start gap-1.5"><CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />{p.point}</span>
                <Quote text={p.quote} />
              </li>
            ))}
          </ul>
        </div>
        <div>
          <Label className="text-amber-600">Weaknesses &amp; how to fix them</Label>
          <ul className="space-y-2">
            {data.cons.map((c) => (
              <li key={c.point} className="text-xs text-zinc-700">
                <span className="flex items-start gap-1.5"><XCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" />{c.point}</span>
                <Quote text={c.quote} />
                {c.fix && <p className="mt-0.5 pl-5 text-[11px] text-zinc-500"><span className="font-semibold text-zinc-600">Fix:</span> {c.fix}</p>}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {data.red_flags.length > 0 && (
        <div className="rounded-xl border border-red-100 bg-red-50/50 p-3">
          <Label className="text-red-500">Red flags a recruiter may notice</Label>
          <ul className="space-y-1.5">
            {data.red_flags.map((f) => (
              <li key={f.issue} className="text-xs text-zinc-700">• {f.issue}<Quote text={f.quote} /></li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <Label>ATS-style format checks</Label>
        <div className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
          {data.ats_checks.map((c) => (
            <p key={c.label} className="flex items-center gap-1.5 text-xs text-zinc-600">
              {c.ok ? <Check className="h-3.5 w-3.5 text-emerald-500" /> : <X className="h-3.5 w-3.5 text-red-400" />}
              {c.label}{c.detail && <span className="text-zinc-400"> · {c.detail}</span>}
            </p>
          ))}
        </div>
        <p className="mt-2 text-[10px] text-zinc-400">
          The ATS-style score is calculated from keyword coverage (60% must-have, 15% nice-to-have) and these format checks (25%). Real ATS systems differ — treat it as a guide.
        </p>
      </div>
    </div>
  );
}

function ResumePreview({ c }: { c: ResumeContent }) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-5 font-[system-ui] text-[12px] leading-relaxed text-zinc-800 shadow-inner">
      <p className="text-lg font-bold text-zinc-900">{c.name || "Your name"}</p>
      {c.contact_line && <p className="text-[11px] text-zinc-500">{c.contact_line}</p>}
      {c.headline && <p className="mt-1 font-semibold text-blue-700">{c.headline}</p>}
      {c.summary && (<><PreviewHeading>Summary</PreviewHeading><p>{c.summary}</p></>)}
      {c.skills.length > 0 && (
        <>
          <PreviewHeading>Skills</PreviewHeading>
          {c.skills.map((g) => <p key={g.group}><b>{g.group}:</b> {g.items.join(", ")}</p>)}
        </>
      )}
      {c.experience.length > 0 && (
        <>
          <PreviewHeading>Experience</PreviewHeading>
          {c.experience.map((e, i) => (
            <div key={i} className="mb-2">
              <p className="font-semibold">{[e.title, e.company].filter(Boolean).join(" — ")} <span className="font-normal text-zinc-500">{[e.dates, e.location].filter(Boolean).join(" · ")}</span></p>
              <ul className="ml-4 list-disc">{e.bullets.map((b, j) => <li key={j}>{b.text}</li>)}</ul>
            </div>
          ))}
        </>
      )}
      {c.projects.length > 0 && (
        <>
          <PreviewHeading>Projects</PreviewHeading>
          {c.projects.map((p, i) => (
            <div key={i} className="mb-2">
              <p className="font-semibold">{p.name} {p.tech && <span className="font-normal text-zinc-500">({p.tech})</span>}</p>
              <ul className="ml-4 list-disc">{p.bullets.map((b, j) => <li key={j}>{b.text}</li>)}</ul>
            </div>
          ))}
        </>
      )}
      {c.education.length > 0 && (
        <>
          <PreviewHeading>Education</PreviewHeading>
          {c.education.map((ed, i) => (
            <p key={i}><b>{[ed.degree, ed.school].filter(Boolean).join(" — ")}</b> <span className="text-zinc-500">{[ed.dates, ed.details].filter(Boolean).join(" · ")}</span></p>
          ))}
        </>
      )}
      {c.certifications.length > 0 && (<><PreviewHeading>Certifications</PreviewHeading><ul className="ml-4 list-disc">{c.certifications.map((x) => <li key={x}>{x}</li>)}</ul></>)}
      {c.achievements.length > 0 && (<><PreviewHeading>Achievements</PreviewHeading><ul className="ml-4 list-disc">{c.achievements.map((a, i) => <li key={i}>{a.text}</li>)}</ul></>)}
    </div>
  );
}

function PreviewHeading({ children }: { children: React.ReactNode }) {
  return <p className="mb-1 mt-3 border-b border-zinc-300 pb-0.5 text-[11px] font-bold uppercase tracking-wider text-zinc-700">{children}</p>;
}

/** Section A. */
export function TailoredBody({
  reportId, data, onNewVersion, regenerating, regenError,
}: {
  reportId: string;
  data: TailoredSection;
  onNewVersion: () => void;
  regenerating: boolean;
  regenError: string | null;
}) {
  const [shown, setShown] = useState<number>(data.version);
  const viewing = shown === data.version;
  const before = data.coverage_before?.percent;
  const after = data.coverage_after?.percent;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2 rounded-xl border border-zinc-200 bg-zinc-50 px-3 py-2">
          <span className={cn("text-lg font-bold", scoreTone(before).text)}>{before ?? "—"}%</span>
          <ArrowRight className="h-4 w-4 text-zinc-400" />
          <span className={cn("text-lg font-bold", scoreTone(after).text)}>{after ?? "—"}%</span>
          <span className="ml-1 text-[11px] leading-tight text-zinc-500">job keywords<br />covered</span>
        </div>
        <p className="flex min-w-[220px] flex-1 items-start gap-1.5 text-[11px] text-zinc-500">
          <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600" />
          <span>
            Built only from your resume: {data.integrity.bullets_kept} lines kept
            {data.integrity.bullets_removed > 0 && `, ${data.integrity.bullets_removed} AI line${data.integrity.bullets_removed === 1 ? "" : "s"} removed for adding facts you didn't write`}
            {data.integrity.skills_removed.length > 0 && `. Skills you don't list yet (see Resources): ${data.integrity.skills_removed.join(", ")}`}.
          </span>
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {data.versions.length > 1 && (
          <div className="inline-flex rounded-lg border border-zinc-200 bg-zinc-100 p-0.5 text-[11px] font-semibold">
            {data.versions.map((v) => (
              <button key={v} type="button" onClick={() => setShown(v)}
                className={cn("rounded-md px-2.5 py-1", shown === v ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500")}>
                v{v}
              </button>
            ))}
          </div>
        )}
        <a href={resumeDownloadUrl(reportId, shown, "pdf")}
          className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-zinc-800">
          <Download className="h-3.5 w-3.5" /> PDF (v{shown})
        </a>
        <a href={resumeDownloadUrl(reportId, shown, "docx")}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 hover:bg-zinc-50">
          <Download className="h-3.5 w-3.5" /> Word (v{shown})
        </a>
        <button type="button" onClick={onNewVersion} disabled={regenerating}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 hover:bg-zinc-50 disabled:opacity-60">
          {regenerating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />}
          Generate another version
        </button>
        {regenError && <span className="text-[11px] text-red-500">{regenError}</span>}
      </div>

      {viewing ? (
        <ResumePreview c={data.content} />
      ) : (
        <p className="rounded-xl border border-dashed border-zinc-300 p-4 text-xs text-zinc-500">
          Preview shows the latest version (v{data.version}). Use the buttons above to download v{shown}.
        </p>
      )}
      <p className="text-[10px] text-zinc-400">Always read it through before sending — you know your experience best.</p>
    </div>
  );
}
