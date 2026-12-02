"use client";

import { useState } from "react";
import Link from "next/link";
import { ChevronDown, ExternalLink as ExtIcon, Mail, Mic, Trash2 } from "lucide-react";
import { Linkedin } from "./ui";
import { cn } from "@/lib/utils";
import {
  STATUSES, removeApplication, setNotes, setStatus, toggleReplied, useApplications,
  type AppStatus, type Application,
} from "./applications";

const COLUMN_TONE: Record<AppStatus, string> = {
  saved: "border-zinc-200", applied: "border-blue-200", hr_contacted: "border-indigo-200", assessment: "border-amber-200",
  interview: "border-violet-200", selected: "border-emerald-300", rejected: "border-red-200",
};

function Card({ app }: { app: Application }) {
  const [open, setOpen] = useState(false);
  const replies = app.outreach.filter((o) => o.replied).length;
  const best = app.mocks.reduce<number | null>((m, a) => (a.overall != null && (m == null || a.overall > m) ? a.overall : m), null);
  const last = app.mocks.length ? app.mocks[app.mocks.length - 1] : null;

  return (
    <div className="rounded-lg border border-zinc-200 bg-white p-2.5 shadow-sm">
      <p className="text-[13px] font-semibold leading-snug text-zinc-900">{app.role}</p>
      <p className="text-[11px] text-zinc-500">{app.company || "Company not set"}</p>

      <select value={app.status} onChange={(e) => setStatus(app.id, e.target.value as AppStatus)}
        aria-label="Application status"
        className="mt-2 w-full rounded-md border border-zinc-200 bg-zinc-50 px-1.5 py-1 text-[11px] font-medium text-zinc-700">
        {STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
      </select>

      <div className="mt-2 flex flex-wrap gap-x-2.5 gap-y-1 text-[10px] text-zinc-500">
        <span title="Outreach messages you marked as sent">✉ {app.outreach.length} sent · {replies} repl{replies === 1 ? "y" : "ies"}</span>
        {app.mocks.length > 0 && (
          <span className="inline-flex items-center gap-0.5" title="Mock interview overall score (last / best)">
            <Mic className="h-3 w-3" /> {last?.overall ?? "—"}%{app.mocks.length > 1 && ` (best ${best ?? "—"}%)`}
          </span>
        )}
      </div>

      <div className="mt-2 flex items-center justify-between">
        <Link href={`/students?report=${app.id}`} className="inline-flex items-center gap-1 text-[11px] font-semibold text-emerald-700 hover:underline">
          Open report <ExtIcon className="h-3 w-3" />
        </Link>
        <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
          className="inline-flex items-center text-[11px] text-zinc-500 hover:text-zinc-800">
          Details <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
        </button>
      </div>

      {open && (
        <div className="mt-2 space-y-2 border-t border-zinc-100 pt-2">
          {app.outreach.length > 0 ? (
            <ul className="space-y-1">
              {app.outreach.map((o) => (
                <li key={o.id} className="flex items-center gap-1.5 text-[11px] text-zinc-600">
                  {o.channel === "email" ? <Mail className="h-3 w-3 shrink-0" /> : <Linkedin className="h-3 w-3 shrink-0" />}
                  <span className="flex-1 truncate" title={`${o.style} · ${new Date(o.sentAt).toLocaleString()}`}>
                    {o.contactName} · {new Date(o.sentAt).toLocaleDateString()}
                  </span>
                  <label className="flex items-center gap-1 text-[10px]">
                    <input type="checkbox" checked={o.replied} onChange={() => toggleReplied(app.id, o.id)} className="h-3 w-3" /> replied
                  </label>
                </li>
              ))}
            </ul>
          ) : <p className="text-[11px] text-zinc-400">No outreach logged yet.</p>}
          <textarea defaultValue={app.notes} onBlur={(e) => setNotes(app.id, e.target.value)} rows={2} placeholder="Notes (dates, contacts, next steps)…"
            className="w-full resize-y rounded-md border border-zinc-200 px-2 py-1 text-[11px] outline-none focus:border-emerald-400" />
          <p className="text-[10px] text-zinc-400">
            {app.history.map((h) => `${STATUSES.find((s) => s.key === h.status)?.label} ${new Date(h.at).toLocaleDateString()}`).join(" → ")}
          </p>
          <button type="button" onClick={() => { if (window.confirm("Remove this application from your list?")) removeApplication(app.id); }}
            className="inline-flex items-center gap-1 text-[10px] text-red-500 hover:underline">
            <Trash2 className="h-3 w-3" /> Remove
          </button>
        </div>
      )}
    </div>
  );
}

export default function ApplicationsBoard() {
  const apps = useApplications();
  if (apps.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-zinc-300 bg-white px-5 py-10 text-center text-sm text-zinc-500">
        No applications yet. Every Interview Ready report you build is saved here automatically, so you can track where
        you&rsquo;ve applied, who you&rsquo;ve contacted, and your mock interview scores.
      </div>
    );
  }
  return (
    <div>
      <div className="flex gap-3 overflow-x-auto pb-3">
        {STATUSES.map((s) => {
          const items = apps.filter((a) => a.status === s.key);
          return (
            <div key={s.key} className={cn("w-56 shrink-0 rounded-xl border-t-4 bg-zinc-100/70 p-2", COLUMN_TONE[s.key])}>
              <p className="mb-2 flex items-center justify-between px-1 text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
                {s.label} <span className="rounded-full bg-white px-1.5 text-[10px] text-zinc-500">{items.length}</span>
              </p>
              <div className="space-y-2">
                {items.map((a) => <Card key={a.id} app={a} />)}
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-1 text-[11px] text-zinc-400">
        Saved in this browser only (no account needed). Reports — and their resume downloads — are kept on our side for 7 days.
      </p>
    </div>
  );
}
