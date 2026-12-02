"use client";

import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowRight, CheckCircle2, Link2, Loader2, Target } from "lucide-react";
import { cn } from "@/lib/utils";
import { logOutreach, upsertFromReport, useApplications } from "./applications";
import { ContactsBody, OutreachBody } from "./ContactsOutreach";
import { ReviewBody, TailoredBody } from "./ResumeSections";
import { CompanyBody, QuestionsBody, ResourcesBody } from "./ResearchSections";
import {
  isError, type CompanySection, type Contact, type ContactsSection, type OutreachSection, type QuestionsSection,
  type ResourcesSection, type ReviewSection, type TailoredSection,
} from "./types";
import { CopyButton, Label, ScoreRing, SectionCard, scoreTone } from "./ui";
import { newResumeVersion, useReportStream } from "./useReportStream";

const NAV = [
  { id: "sec-f", label: "Resume review" },
  { id: "sec-a", label: "Tailored resume" },
  { id: "sec-b", label: "HR contacts" },
  { id: "sec-e", label: "Outreach" },
  { id: "sec-c", label: "Interview questions" },
  { id: "sec-d", label: "Resources" },
  { id: "sec-g", label: "Company" },
];
const TOTAL_SECTIONS = 8;

export default function ReportView({ reportId }: { reportId: string }) {
  const { meta, sections, setSections, done, error } = useReportStream(reportId);
  const [regenerating, setRegenerating] = useState(false);
  const [regenError, setRegenError] = useState<string | null>(null);
  const [contact, setContact] = useState<Contact | null>(null);
  const applications = useApplications();
  const application = applications.find((a) => a.id === reportId);

  // Every report becomes an entry in "My applications" (browser storage only).
  useEffect(() => {
    if (meta) upsertFromReport(reportId, meta.role_title, meta.company_name || "");
  }, [meta, reportId]);

  const sentKeys = useMemo(
    () => new Set((application?.outreach || []).map((o) => `${o.contactName}|${o.channel}|${o.style}`)),
    [application],
  );
  const markSent = (channel: "email" | "linkedin", style: string) =>
    logOutreach(reportId, { contactName: contact?.name || "Hiring team", channel, style });

  if (error) {
    return (
      <div className="flex items-start gap-2 rounded-2xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-800">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {error}
      </div>
    );
  }

  const review = sections.resume_review;
  const tailored = sections.tailored_resume;
  const questions = sections.interview_questions;
  const resources = sections.resources;
  const company = sections.company_intel;
  const ready = Object.keys(sections).length;

  const r = review && !isError(review) ? (review as ReviewSection) : null;
  const t = tailored && !isError(tailored) ? (tailored as TailoredSection) : null;

  const regenerate = async () => {
    setRegenerating(true);
    setRegenError(null);
    try {
      const payload = await newResumeVersion(reportId);
      setSections((prev) => ({ ...prev, tailored_resume: payload }));
    } catch (e) {
      setRegenError(e instanceof Error ? e.message : "Couldn't create a new version.");
    } finally {
      setRegenerating(false);
    }
  };

  const shareUrl = typeof window !== "undefined" ? `${window.location.origin}/students?report=${reportId}` : "";

  return (
    <div className="space-y-5">
      {/* Summary */}
      <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-emerald-600">Interview Ready report</p>
            <h2 className="mt-0.5 text-lg font-bold text-zinc-900">
              {meta?.role_title || "…"}{meta?.company_name ? ` · ${meta.company_name}` : ""}
            </h2>
            <p className="mt-0.5 flex items-center gap-1.5 text-[11px] text-zinc-500">
              {done ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> : <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              {done ? "All sections ready" : `${ready} of ${TOTAL_SECTIONS} sections ready — the rest appear as they finish`}
              {meta?.expires_at && ` · kept until ${new Date(meta.expires_at).toLocaleDateString()}`}
            </p>
          </div>
          {shareUrl && <CopyButton text={shareUrl} label="Copy report link" />}
        </div>

        <div className="mt-5 grid gap-5 md:grid-cols-[auto_1fr]">
          <div className="flex items-start gap-5">
            <ScoreRing value={r?.fit_score} label="Fit" size={72} />
            <ScoreRing value={r?.ats_score} label="ATS-style" size={72} />
            <div className="flex flex-col items-center gap-1">
              <div className="flex h-[72px] items-center gap-1.5">
                <span className={cn("text-lg font-bold", scoreTone(t?.coverage_before?.percent).text)}>{t?.coverage_before?.percent ?? "—"}%</span>
                <ArrowRight className="h-4 w-4 text-zinc-400" />
                <span className={cn("text-lg font-bold", scoreTone(t?.coverage_after?.percent).text)}>{t?.coverage_after?.percent ?? "—"}%</span>
              </div>
              <span className="text-[11px] font-medium text-zinc-500">Keywords, before → after</span>
            </div>
          </div>
          <div>
            <Label><Target className="mr-1 inline h-3 w-3" />Do these 3 things before you apply</Label>
            {r ? (
              <ol className="list-decimal space-y-1 pl-4 text-sm text-zinc-700">{r.top_actions.map((a) => <li key={a}>{a}</li>)}</ol>
            ) : (
              <div className="space-y-2"><div className="h-3 w-3/4 animate-pulse rounded bg-zinc-100" /><div className="h-3 w-2/3 animate-pulse rounded bg-zinc-100" /></div>
            )}
          </div>
        </div>

        <nav className="mt-5 flex flex-wrap gap-1.5 border-t border-zinc-100 pt-4" aria-label="Report sections">
          {NAV.map((n) => (
            <a key={n.id} href={`#${n.id}`} className="rounded-md px-2 py-1 text-[11px] font-semibold text-zinc-600 hover:bg-zinc-100">
              <Link2 className="mr-1 inline h-3 w-3 text-zinc-400" />{n.label}
            </a>
          ))}
        </nav>
      </div>

      <SectionCard id="sec-f" letter="F" title="Resume review" subtitle="Strengths, weaknesses and ATS-style checks for this job"
        loading={!review} loadingText="Reviewing your resume against the job…" error={isError(review) ? review.error : null}>
        {r && <ReviewBody data={r} />}
      </SectionCard>

      <SectionCard id="sec-a" letter="A" title="Tailored resume" subtitle="Your resume, rewritten for this job — only facts you already have"
        loading={!tailored} loadingText="Rewriting your resume for this job…" error={isError(tailored) ? tailored.error : null}>
        {t && <TailoredBody reportId={reportId} data={t} onNewVersion={regenerate} regenerating={regenerating} regenError={regenError} />}
      </SectionCard>

      <SectionCard id="sec-b" letter="B" title="HR & hiring contacts" subtitle="People at the company found on LinkedIn, with how sure we are"
        loading={!sections.hr_contacts} loadingText="Searching LinkedIn for recruiters and hiring managers…"
        error={isError(sections.hr_contacts) ? sections.hr_contacts.error : null}>
        {sections.hr_contacts && !isError(sections.hr_contacts) && (
          <ContactsBody data={sections.hr_contacts as ContactsSection} selected={contact} onSelect={setContact} />
        )}
      </SectionCard>

      <SectionCard id="sec-e" letter="E" title="Outreach messages" subtitle="3 emails and 3 LinkedIn notes — different styles, ready to copy"
        loading={!sections.outreach} loadingText="Writing your outreach messages…"
        error={isError(sections.outreach) ? sections.outreach.error : null}>
        {sections.outreach && !isError(sections.outreach) && (
          <OutreachBody data={sections.outreach as OutreachSection} contact={contact} onSent={markSent} sentKeys={sentKeys} />
        )}
      </SectionCard>

      <SectionCard id="sec-c" letter="C" title="Interview questions" subtitle="From real interview reports online, plus AI predictions"
        loading={!questions} loadingText="Searching interview reports and preparing answers…" error={isError(questions) ? questions.error : null}>
        {questions && !isError(questions) && <QuestionsBody data={questions as QuestionsSection} />}
      </SectionCard>

      <SectionCard id="sec-d" letter="D" title="Resources to close skill gaps" subtitle="Courses, certifications and videos for the skills you're missing"
        loading={!resources} loadingText="Finding courses and tutorials…" error={isError(resources) ? resources.error : null}>
        {resources && !isError(resources) && <ResourcesBody data={resources as ResourcesSection} />}
      </SectionCard>

      <SectionCard id="sec-g" letter="G" title="Company intelligence" subtitle="What the company does, recent news, and how to use it"
        loading={!company} loadingText="Researching the company…" error={isError(company) ? company.error : null}>
        {company && !isError(company) && <CompanyBody data={company as CompanySection} />}
      </SectionCard>

    </div>
  );
}
