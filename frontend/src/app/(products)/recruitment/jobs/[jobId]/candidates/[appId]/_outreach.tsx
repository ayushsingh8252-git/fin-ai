"use client";

/** AI-drafted candidate emails that only a person can send (roadmap #15), and
 *  calendar-checked open interview slots (#16). */
import { useEffect, useState } from "react";
import { CalendarSearch, Loader2, Mail, Send, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import {
  createEmailDraft, discardEmailDraft, editEmailDraft, errorMessage, findInterviewSlots, listEmailDrafts, sendEmailDraft,
  type EmailDraft, type EmailDraftKind, type OpenSlots,
} from "@/lib/recruitmentApi";
import { Panel, EmptyNote, Tag, btnPrimary, btnSecondary, inputCls } from "./_ui";

const KIND_LABEL: Record<EmailDraftKind, string> = {
  next_round: "Invite to next round", rejection: "Rejection", follow_up: "Follow-up", offer_note: "Offer is coming", custom: "Custom",
};
const STATUS_TONE: Record<EmailDraft["status"], string> = {
  draft: "bg-amber-50 text-amber-700", sent: "bg-emerald-50 text-emerald-700",
  failed: "bg-rose-50 text-rose-700", discarded: "bg-zinc-100 text-zinc-500",
};

function DraftCard({ draft, onChange }: { draft: EmailDraft; onChange: (d: EmailDraft) => void }) {
  const { toast } = useToast();
  const [subject, setSubject] = useState(draft.subject);
  const [body, setBody] = useState(draft.body);
  const [busy, setBusy] = useState<"send" | "discard" | null>(null);
  const editable = draft.status === "draft" || draft.status === "failed";
  const dirty = subject !== draft.subject || body !== draft.body;

  const send = async () => {
    setBusy("send");
    try {
      if (dirty) await editEmailDraft(draft.id, { subject, body });
      const d = await sendEmailDraft(draft.id);
      onChange(d);
      toast(d.status === "sent" ? "success" : "error", d.status === "sent" ? "Email sent." : `Not sent: ${d.error}`);
    } catch (e) {
      toast("error", errorMessage(e));
    } finally {
      setBusy(null);
    }
  };
  const discard = async () => {
    setBusy("discard");
    try { onChange(await discardEmailDraft(draft.id)); } catch (e) { toast("error", errorMessage(e)); } finally { setBusy(null); }
  };

  return (
    <div className="space-y-2 rounded-lg border border-zinc-200 p-3">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Tag>{KIND_LABEL[draft.kind]}</Tag>
        <span className={cn("rounded px-1.5 py-0.5 font-medium", STATUS_TONE[draft.status])}>{draft.status}</span>
        <span className="text-zinc-400">to {draft.to_email || "no email on file"}</span>
        {draft.sent_at && <span className="text-zinc-400">sent {new Date(draft.sent_at).toLocaleString()}</span>}
      </div>
      {draft.error && <p className="text-xs text-rose-600">{draft.error}</p>}
      {editable ? (
        <>
          <input className={inputCls} value={subject} onChange={(e) => setSubject(e.target.value)} maxLength={200} aria-label="Subject" />
          <textarea className={cn(inputCls, "h-40 py-2 leading-relaxed")} value={body} onChange={(e) => setBody(e.target.value)} maxLength={8000} aria-label="Body" />
          <p className="text-[11px] text-zinc-400">Written by AI. Check names, dates and anything in [brackets] before sending.</p>
          <div className="flex justify-end gap-2">
            <Button className={btnSecondary} onClick={discard} disabled={busy !== null}>Discard</Button>
            <Button className={btnPrimary} onClick={send} disabled={busy !== null || !draft.to_email || !subject.trim() || !body.trim()}>
              {busy === "send" ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Send className="mr-1.5 h-4 w-4" />}
              Approve and send
            </Button>
          </div>
        </>
      ) : (
        <div className="text-[13px] text-zinc-700">
          <p className="font-medium">{draft.subject}</p>
          <p className="mt-1 whitespace-pre-wrap text-zinc-600">{draft.body}</p>
        </div>
      )}
    </div>
  );
}

export function EmailDraftsPanel({ applicationId }: { applicationId: string }) {
  const [drafts, setDrafts] = useState<EmailDraft[] | null>(null);
  const [kind, setKind] = useState<EmailDraftKind>("next_round");
  const [instructions, setInstructions] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listEmailDrafts(applicationId)
      .then((r) => { if (!cancelled) setDrafts(r.drafts); })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [applicationId]);

  const generate = async () => {
    setBusy(true);
    setError(null);
    try {
      const d = await createEmailDraft(applicationId, kind, instructions);
      setDrafts((cur) => [d, ...(cur || [])]);
      setInstructions("");
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const visible = (drafts || []).filter((d) => d.status !== "discarded");
  return (
    <Panel title="Candidate emails" description="The AI writes a draft; nothing is sent until you approve it.">
      <div className="space-y-3">
        <div className="flex flex-wrap items-end gap-2">
          <select className={cn(inputCls, "w-auto")} value={kind} onChange={(e) => setKind(e.target.value as EmailDraftKind)} aria-label="Email type">
            {(Object.keys(KIND_LABEL) as EmailDraftKind[]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
          </select>
          <input className={cn(inputCls, "min-w-[200px] flex-1")} value={instructions} onChange={(e) => setInstructions(e.target.value)}
            maxLength={1000} placeholder="Optional: what to include (e.g. propose Tuesday or Wednesday)" />
          <Button className={btnPrimary} onClick={generate} disabled={busy}>
            {busy ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Sparkles className="mr-1.5 h-4 w-4" />} Draft email
          </Button>
        </div>
        {kind === "rejection" && <p className="text-[11px] text-zinc-500">Rejection drafts never state the internal reject reason.</p>}
        {error && <p className="text-[13px] text-rose-600">{error}</p>}
        {drafts === null && !error && <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />}
        {drafts !== null && visible.length === 0 && <EmptyNote><Mail className="mr-1 inline h-3.5 w-3.5" />No emails drafted yet.</EmptyNote>}
        {visible.map((d) => (
          <DraftCard key={d.id} draft={d} onChange={(nd) => setDrafts((cur) => (cur || []).map((x) => (x.id === nd.id ? nd : x)))} />
        ))}
      </div>
    </Panel>
  );
}

export function SlotFinderPanel() {
  const [emails, setEmails] = useState("");
  const [duration, setDuration] = useState(45);
  const [result, setResult] = useState<OpenSlots | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const find = async () => {
    setBusy(true);
    setError(null);
    try {
      setResult(await findInterviewSlots(emails.split(",").map((e) => e.trim()).filter(Boolean), { duration, days: 7 }));
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Find interview times" description="Checks interviewers' Google Calendars for times when everyone is free (weekdays, 9:00 to 18:00 your time).">
      <div className="space-y-3">
        <div className="flex flex-wrap items-end gap-2">
          <input className={cn(inputCls, "min-w-[220px] flex-1")} value={emails} onChange={(e) => setEmails(e.target.value)}
            placeholder="Interviewer emails, comma separated (blank = your calendar)" />
          <select className={cn(inputCls, "w-auto")} value={duration} onChange={(e) => setDuration(Number(e.target.value))} aria-label="Duration">
            {[30, 45, 60, 90].map((m) => <option key={m} value={m}>{m} min</option>)}
          </select>
          <Button className={btnSecondary} onClick={find} disabled={busy}>
            {busy ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <CalendarSearch className="mr-1.5 h-4 w-4" />} Find times
          </Button>
        </div>
        {error && <p className="text-[13px] text-rose-600">{error}</p>}
        {result && (result.status === "not_connected" || result.status === "error") && (
          <p className="text-[13px] text-amber-700">Calendars could not be checked: {result.reason}. No times are suggested without checking.</p>
        )}
        {result?.note && <p className="text-xs text-amber-700">{result.note}</p>}
        {result && (result.status === "ok" || result.status === "partial") && (
          result.slots.length === 0 ? <EmptyNote>No shared free time in the next 7 days.</EmptyNote> : (
            <div className="flex flex-wrap gap-1.5">
              {result.slots.map((s) => (
                <span key={s.start} className="rounded-md border border-zinc-200 bg-zinc-50 px-2 py-1 text-[12px] text-zinc-700">
                  {new Date(s.start).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}
                </span>
              ))}
            </div>
          )
        )}
      </div>
    </Panel>
  );
}
