"use client";

import { useMemo, useState } from "react";
import { BookOpen, Briefcase, ChevronDown, Globe, Lightbulb, Newspaper, Phone, Sparkles, Zap } from "lucide-react";
import { cn } from "@/lib/utils";
import type { CompanySection, QuestionsSection, ResourcesSection } from "./types";
import { Chip, ExternalLink, Label } from "./ui";

/** Section C. */
export function QuestionsBody({ data }: { data: QuestionsSection }) {
  const categories = useMemo(() => Array.from(new Set(data.questions.map((q) => q.category))), [data.questions]);
  const [filter, setFilter] = useState<string>("All");
  const [open, setOpen] = useState<number | null>(null);
  const shown = data.questions.filter((q) => filter === "All" || q.category === filter);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-1.5">
        {["All", ...categories].map((c) => (
          <button key={c} type="button" onClick={() => setFilter(c)}
            className={cn("rounded-full border px-2.5 py-1 text-[11px] font-semibold",
              filter === c ? "border-zinc-900 bg-zinc-900 text-white" : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50")}>
            {c}{c === "All" ? ` (${data.questions.length})` : ""}
          </button>
        ))}
        <span className="ml-auto text-[11px] text-zinc-500">
          {data.seen_online_count} found in real interview reports · {data.questions.length - data.seen_online_count} AI-predicted
        </span>
      </div>

      <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
        {shown.map((q, i) => (
          <div key={q.question}>
            <button type="button" onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i}
              className="flex w-full items-start gap-3 px-3.5 py-3 text-left hover:bg-zinc-50">
              <span className="flex-1 text-xs font-medium text-zinc-800">{q.question}</span>
              {q.source ? <Chip tone="green"><Globe className="h-3 w-3" />Seen online</Chip> : <Chip><Sparkles className="h-3 w-3" />AI-predicted</Chip>}
              <ChevronDown className={cn("h-4 w-4 shrink-0 text-zinc-400 transition-transform", open === i && "rotate-180")} />
            </button>
            {open === i && (
              <div className="space-y-2 px-3.5 pb-4 text-xs">
                <p className="text-[11px] text-zinc-400">{q.category}</p>
                {q.why_they_ask && <p className="text-zinc-600"><span className="font-semibold text-zinc-700">Why they ask: </span>{q.why_they_ask}</p>}
                {q.answer_outline.length > 0 && (
                  <div className="rounded-lg border border-blue-100 bg-blue-50/60 p-3">
                    <Label className="text-blue-600">How to answer (from your resume)</Label>
                    <ul className="list-disc space-y-1 pl-4 text-zinc-700">{q.answer_outline.map((a) => <li key={a}>{a}</li>)}</ul>
                    <p className="mt-1.5 text-[10px] text-zinc-400">Fill any [bracketed part] with your own real details.</p>
                  </div>
                )}
                {q.source && <p className="text-[11px] text-zinc-500">Source: <ExternalLink href={q.source.url}>{q.source.title || q.source.url}</ExternalLink></p>}
              </div>
            )}
          </div>
        ))}
      </div>
      {data.sources.length > 0 && (
        <p className="text-[10px] text-zinc-400">
          Researched from {data.sources.length} public page{data.sources.length === 1 ? "" : "s"}:{" "}
          {data.sources.slice(0, 4).map((s, i) => (
            <span key={s.url}>{i > 0 && ", "}<ExternalLink href={s.url} className="text-zinc-500">{new URL(s.url).hostname.replace(/^www\./, "")}</ExternalLink></span>
          ))}
        </p>
      )}
    </div>
  );
}

/** Section D. */
export function ResourcesBody({ data }: { data: ResourcesSection }) {
  if (data.gaps.length === 0) return <p className="text-sm text-zinc-600">{data.note || "No skill gaps found against this job."}</p>;
  return (
    <div className="grid gap-3 md:grid-cols-3">
      {data.gaps.map((g) => (
        <div key={g.skill} className="flex flex-col rounded-xl border border-zinc-200 p-3.5">
          <div className="flex flex-wrap items-center gap-1.5">
            <p className="text-sm font-semibold text-zinc-900">{g.skill}</p>
            {g.required ? <Chip tone="red">Required</Chip> : <Chip>Nice to have</Chip>}
            {g.quick_win && <Chip tone="green"><Zap className="h-3 w-3" />Quick win</Chip>}
          </div>
          {g.time_estimate && <p className="mt-1 text-[11px] text-zinc-500">About {g.time_estimate}</p>}
          <ul className="mt-2.5 flex-1 space-y-2">
            {g.resources.length === 0 && <li className="text-[11px] text-zinc-400">No good resource found in search — try the official docs.</li>}
            {g.resources.map((r) => (
              <li key={r.url} className="text-xs">
                <ExternalLink href={r.url} className="font-medium">{r.title || r.url}</ExternalLink>
                <div className="mt-0.5 flex flex-wrap gap-1">
                  <Chip>{r.kind}</Chip>
                  <Chip tone={r.cost === "free" ? "green" : r.cost === "paid" ? "amber" : "zinc"}>{r.cost}</Chip>
                </div>
                {r.why && <p className="mt-0.5 text-[11px] text-zinc-500">{r.why}</p>}
              </li>
            ))}
          </ul>
          {g.resume_line_after && (
            <p className="mt-3 rounded-lg bg-zinc-50 p-2 text-[11px] text-zinc-600">
              <span className="font-semibold">After you&rsquo;ve learned it, add:</span> {g.resume_line_after}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

const FACT_LABELS: Record<string, string> = {
  industry: "Industry", employees: "Employees", founded_year: "Founded", hq: "Headquarters",
  phone: "Company phone", linkedin_url: "LinkedIn", website: "Website",
};

/** Section G. */
export function CompanyBody({ data }: { data: CompanySection }) {
  if (!data.available) return <p className="text-sm text-zinc-600">{data.reason}</p>;
  const facts = Object.entries(data.facts || {});
  return (
    <div className="space-y-5">
      {data.overview && <p className="text-sm text-zinc-700">{data.overview}</p>}
      {data.products && data.products.length > 0 && (
        <div className="flex flex-wrap gap-1.5">{data.products.map((p) => <Chip key={p} tone="blue">{p}</Chip>)}</div>
      )}

      {facts.length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {facts.map(([k, v]) => (
            <div key={k} className="rounded-lg border border-zinc-100 bg-zinc-50/60 px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-zinc-400">{FACT_LABELS[k] || k}</p>
              {k === "linkedin_url" || k === "website" ? (
                <ExternalLink href={String(v)} className="break-all text-xs">{String(v).replace(/^https?:\/\/(www\.)?/, "")}</ExternalLink>
              ) : k === "phone" ? (
                <p className="flex items-center gap-1 text-xs font-medium text-zinc-700"><Phone className="h-3 w-3" />{String(v)}</p>
              ) : (
                <p className="text-xs font-medium text-zinc-700">{typeof v === "number" ? v.toLocaleString() : String(v)}</p>
              )}
            </div>
          ))}
        </div>
      )}

      <div className="grid gap-5 md:grid-cols-2">
        <div>
          <Label><Newspaper className="mr-1 inline h-3 w-3" />Recent developments</Label>
          {data.recent_developments && data.recent_developments.length > 0 ? (
            <ul className="space-y-2">
              {data.recent_developments.map((d) => (
                <li key={d.url} className="text-xs text-zinc-700">
                  {d.point}{" "}
                  <ExternalLink href={d.url} className="text-[11px]">source{d.date ? ` · ${d.date.slice(0, 16)}` : ""}</ExternalLink>
                </li>
              ))}
            </ul>
          ) : <p className="text-xs text-zinc-400">No recent news found.</p>}
        </div>
        <div>
          <Label><Lightbulb className="mr-1 inline h-3 w-3" />Use this in your interview</Label>
          {data.talking_points && data.talking_points.length > 0 ? (
            <ul className="list-disc space-y-1.5 pl-4 text-xs text-zinc-700">{data.talking_points.map((t) => <li key={t}>{t}</li>)}</ul>
          ) : <p className="text-xs text-zinc-400">Not enough public information to suggest talking points.</p>}
        </div>
      </div>

      {(data.technologies?.length || data.departments?.length) ? (
        <div className="grid gap-5 md:grid-cols-2">
          {data.technologies && data.technologies.length > 0 && (
            <div>
              <Label>Technologies detected on their website</Label>
              <div className="flex flex-wrap gap-1">{data.technologies.map((t) => <Chip key={t}>{t}</Chip>)}</div>
            </div>
          )}
          {data.departments && data.departments.length > 0 && (
            <div>
              <Label>Team sizes (approx.)</Label>
              <div className="flex flex-wrap gap-1">{data.departments.map((d) => <Chip key={d.name}>{d.name}: {d.count}</Chip>)}</div>
            </div>
          )}
        </div>
      ) : null}

      {data.openings && data.openings.length > 0 && (
        <div>
          <Label><Briefcase className="mr-1 inline h-3 w-3" />Related openings</Label>
          <ul className="space-y-1">{data.openings.map((o) => <li key={o.url} className="text-xs"><ExternalLink href={o.url}>{o.title || o.url}</ExternalLink></li>)}</ul>
        </div>
      )}
      <p className="flex items-center gap-1 text-[10px] text-zinc-400"><BookOpen className="h-3 w-3" />From the company&rsquo;s website, Apollo.io company data and public news. Check anything important on their official site.</p>
    </div>
  );
}
