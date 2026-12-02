"use client";

import { useState } from "react";
import { Check, Info, Mail, Phone, Send, UserRound } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Contact, ContactsSection, OutreachSection } from "./types";
import { Chip, CopyButton, ExternalLink, Label, Linkedin } from "./ui";

const CONF: Record<Contact["confidence"], { tone: "green" | "amber" | "zinc"; label: string; hint: string }> = {
  high: { tone: "green", label: "High", hint: "Their LinkedIn headline names this company and an HR / hiring role" },
  medium: { tone: "amber", label: "Medium", hint: "Company or role confirmed in the headline, the other only in the search snippet" },
  low: { tone: "zinc", label: "Low", hint: "Weak match — check the profile carefully" },
};

export const firstName = (c: Contact | null) => (c ? c.name.split(/\s+/)[0].replace(/[^\p{L}'-]/gu, "") : "");

/** Section B. */
export function ContactsBody({
  data, selected, onSelect,
}: {
  data: ContactsSection;
  selected: Contact | null;
  onSelect: (c: Contact | null) => void;
}) {
  if (!data.available) return <p className="text-sm text-zinc-600">{data.reason}</p>;
  const contacts = data.contacts || [];
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        {data.company_phone && (
          <span className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-1.5 text-xs text-zinc-700">
            <Phone className="h-3.5 w-3.5 text-zinc-400" /> Company phone: <b>{data.company_phone}</b>
          </span>
        )}
        {data.company_linkedin && (
          <ExternalLink href={data.company_linkedin} className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-xs">
            <Linkedin className="h-3.5 w-3.5" /> Company LinkedIn page
          </ExternalLink>
        )}
        {(data.published_emails || []).map((p) => (
          <span key={p.email} className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-800">
            <Mail className="h-3.5 w-3.5" /> {p.email}
            <ExternalLink href={p.source_url} className="text-[10px] text-emerald-700">published here</ExternalLink>
          </span>
        ))}
      </div>

      {contacts.length === 0 ? (
        <p className="text-sm text-zinc-500">
          No HR or hiring contacts at this company turned up in public LinkedIn results. Try the company LinkedIn page&rsquo;s
          &ldquo;People&rdquo; tab and search &ldquo;recruiter&rdquo; or &ldquo;talent&rdquo;.
        </p>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-zinc-200">
          <table className="w-full min-w-[640px] text-left text-xs">
            <thead className="bg-zinc-50 text-[10px] uppercase tracking-wide text-zinc-400">
              <tr>
                <th className="px-3 py-2">Use</th>
                <th className="px-3 py-2">Name &amp; designation</th>
                <th className="px-3 py-2">LinkedIn</th>
                <th className="px-3 py-2">Email</th>
                <th className="px-3 py-2">Confidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {contacts.map((c) => {
                const on = selected?.linkedin_url === c.linkedin_url;
                return (
                  <tr key={c.linkedin_url} className={cn(on && "bg-emerald-50/50")}>
                    <td className="px-3 py-2.5">
                      <button type="button" onClick={() => onSelect(on ? null : c)} aria-pressed={on}
                        className={cn("rounded-md border px-2 py-1 text-[11px] font-semibold",
                          on ? "border-emerald-600 bg-emerald-600 text-white" : "border-zinc-200 bg-white text-zinc-600 hover:bg-zinc-50")}>
                        {on ? <Check className="h-3 w-3" /> : "Pick"}
                      </button>
                    </td>
                    <td className="px-3 py-2.5">
                      <p className="font-semibold text-zinc-900">{c.name}</p>
                      <p className="text-zinc-500">{c.title || (c.kind === "hr" ? "HR / Recruiting" : "Hiring team")}</p>
                      <Chip tone={c.kind === "hr" ? "blue" : "zinc"}>{c.kind === "hr" ? "HR / Recruiter" : "Hiring manager"}</Chip>
                    </td>
                    <td className="px-3 py-2.5">
                      <ExternalLink href={c.linkedin_url}>View profile</ExternalLink>
                      <p className="text-[10px] text-zinc-400">Found in search</p>
                    </td>
                    <td className="px-3 py-2.5">
                      {c.email ? (
                        <div>
                          <span className="inline-flex items-center gap-1">
                            <span className="font-mono text-[11px] text-zinc-700">{c.email.best_guess}</span>
                            <CopyButton text={c.email.best_guess} label="" />
                          </span>
                          <p className="mt-0.5"><Chip tone="amber">Guessed — not verified</Chip></p>
                          <p className="mt-0.5 text-[10px] text-zinc-400" title={c.email.alternatives.join(", ")}>{c.email.basis}</p>
                        </div>
                      ) : <span className="text-zinc-400">Not found</span>}
                    </td>
                    <td className="px-3 py-2.5" title={CONF[c.confidence].hint}>
                      <Chip tone={CONF[c.confidence].tone}>{CONF[c.confidence].label}</Chip>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <div className="space-y-1">
        {(data.notes || []).map((n) => (
          <p key={n} className="flex items-start gap-1.5 text-[11px] text-zinc-500"><Info className="mt-0.5 h-3 w-3 shrink-0" />{n}</p>
        ))}
        {data.domain_accepts_mail === false && (
          <p className="text-[11px] text-amber-700">This company&rsquo;s domain doesn&rsquo;t accept email, so no addresses were guessed.</p>
        )}
      </div>
    </div>
  );
}

function fill(text: string, name: string) {
  return text.replaceAll("{first_name}", name || "there");
}

/** Section E. */
export function OutreachBody({
  data, contact, onSent, sentKeys,
}: {
  data: OutreachSection;
  contact: Contact | null;
  onSent: (channel: "email" | "linkedin", style: string) => void;
  sentKeys: Set<string>;
}) {
  const [channel, setChannel] = useState<"email" | "linkedin">("email");
  const name = firstName(contact);
  const contactKey = contact?.name || "Hiring team";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-lg border border-zinc-200 bg-zinc-100 p-0.5 text-[12px] font-semibold">
          {(["email", "linkedin"] as const).map((c) => (
            <button key={c} type="button" onClick={() => setChannel(c)}
              className={cn("inline-flex items-center gap-1.5 rounded-md px-3 py-1", channel === c ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-500")}>
              {c === "email" ? <Mail className="h-3.5 w-3.5" /> : <Linkedin className="h-3.5 w-3.5" />}
              {c === "email" ? `Emails (${data.emails.length})` : `LinkedIn notes (${data.linkedin.length})`}
            </button>
          ))}
        </div>
        <p className="flex items-center gap-1.5 text-[11px] text-zinc-500">
          <UserRound className="h-3.5 w-3.5" />
          {contact ? <>Addressed to <b className="text-zinc-700">{contact.name}</b> — pick someone else in section B to switch.</>
            : <>Pick a contact in section B to address these to them (shown as &ldquo;there&rdquo; for now).</>}
        </p>
      </div>

      <div className="grid gap-3 lg:grid-cols-3">
        {(channel === "email" ? data.emails : data.linkedin).map((m) => {
          const isEmail = "subject" in m;
          const subject = isEmail ? fill(m.subject, name) : "";
          const body = fill(isEmail ? m.body : m.text, name);
          const key = `${contactKey}|${channel}|${m.style}`;
          const sent = sentKeys.has(key);
          return (
            <div key={m.style} className="flex flex-col rounded-xl border border-zinc-200 p-3.5">
              <div className="mb-2 flex items-center justify-between gap-2">
                <Label className="mb-0">{m.label}</Label>
                {!isEmail && (
                  <span className={cn("text-[10px]", m.fits_short_limit ? "text-zinc-400" : "text-amber-600")}
                    title="LinkedIn allows 300 characters in a connection note; some free accounts allow 200">
                    {body.length} chars{!m.fits_short_limit && " · may exceed free-account limit"}
                  </span>
                )}
              </div>
              {isEmail && (
                <div className="mb-2 flex items-start justify-between gap-2 rounded-lg bg-zinc-50 px-2.5 py-1.5">
                  <p className="text-xs"><span className="text-zinc-400">Subject: </span><b className="text-zinc-800">{subject}</b></p>
                  <CopyButton text={subject} label="" />
                </div>
              )}
              <p className="flex-1 whitespace-pre-line text-xs leading-relaxed text-zinc-700">{body}</p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <CopyButton text={body} label={isEmail ? "Copy email" : "Copy note"} />
                {isEmail && contact?.email && (
                  <a href={`mailto:${contact.email.best_guess}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50">
                    <Mail className="h-3 w-3" /> Open in mail app
                  </a>
                )}
                <button type="button" disabled={sent} onClick={() => onSent(channel, m.style)}
                  className={cn("ml-auto inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-semibold",
                    sent ? "bg-emerald-50 text-emerald-700" : "bg-zinc-900 text-white hover:bg-zinc-800")}>
                  {sent ? <><Check className="h-3 w-3" /> Logged</> : <><Send className="h-3 w-3" /> Mark as sent</>}
                </button>
              </div>
            </div>
          );
        })}
      </div>
      <p className="text-[10px] text-zinc-400">
        Fin AI never sends anything for you — copy a message, send it yourself, then &ldquo;Mark as sent&rdquo; to track it in My applications.
      </p>
    </div>
  );
}
