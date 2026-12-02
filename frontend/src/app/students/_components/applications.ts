"use client";

import { useSyncExternalStore } from "react";

/** "My applications" — kept in this browser's localStorage only (the
 * Students page is an open demo with no accounts). One application per
 * Interview Ready report; the report holds the resume versions. */

export type AppStatus = "saved" | "applied" | "hr_contacted" | "assessment" | "interview" | "selected" | "rejected";

export const STATUSES: { key: AppStatus; label: string }[] = [
  { key: "saved", label: "Saved" },
  { key: "applied", label: "Applied" },
  { key: "hr_contacted", label: "HR contacted" },
  { key: "assessment", label: "Assessment" },
  { key: "interview", label: "Interview scheduled" },
  { key: "selected", label: "Selected" },
  { key: "rejected", label: "Rejected" },
];

export interface OutreachEntry {
  id: string;
  contactName: string;
  channel: "email" | "linkedin";
  style: string;
  sentAt: string;
  replied: boolean;
}

export interface MockAttempt {
  at: string;
  overall: number | null;
  star: number | null;
}

export interface Application {
  id: string; // = reportId
  role: string;
  company: string;
  status: AppStatus;
  history: { status: AppStatus; at: string }[];
  createdAt: string;
  updatedAt: string;
  outreach: OutreachEntry[];
  mocks: MockAttempt[];
  notes: string;
}

const KEY = "finai:applications";
const EMPTY: Application[] = [];
const listeners = new Set<() => void>();
let cachedRaw: string | null = null;
let cachedApps: Application[] = EMPTY;

function read(): Application[] {
  if (typeof window === "undefined") return EMPTY;
  const raw = window.localStorage.getItem(KEY);
  if (raw === cachedRaw) return cachedApps; // stable reference for useSyncExternalStore
  cachedRaw = raw;
  try {
    const parsed = raw ? (JSON.parse(raw) as Application[]) : EMPTY;
    cachedApps = Array.isArray(parsed) ? parsed : EMPTY;
  } catch {
    cachedApps = EMPTY;
  }
  return cachedApps;
}

function write(apps: Application[]) {
  window.localStorage.setItem(KEY, JSON.stringify(apps));
  listeners.forEach((l) => l());
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  const onStorage = (e: StorageEvent) => { if (e.key === KEY) cb(); }; // other tabs
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", onStorage);
  };
}

export function useApplications(): Application[] {
  return useSyncExternalStore(subscribe, read, () => EMPTY);
}

const now = () => new Date().toISOString();

function update(id: string, fn: (a: Application) => Application) {
  write(read().map((a) => (a.id === id ? { ...fn(a), updatedAt: now() } : a)));
}

export function upsertFromReport(reportId: string, role: string, company: string) {
  const apps = read();
  const existing = apps.find((a) => a.id === reportId);
  if (existing) {
    if (existing.role !== role || existing.company !== company) update(reportId, (a) => ({ ...a, role, company }));
    return;
  }
  const t = now();
  write([
    { id: reportId, role, company, status: "saved", history: [{ status: "saved", at: t }], createdAt: t, updatedAt: t, outreach: [], mocks: [], notes: "" },
    ...apps,
  ]);
}

export function setStatus(id: string, status: AppStatus) {
  update(id, (a) => (a.status === status ? a : { ...a, status, history: [...a.history, { status, at: now() }] }));
}

const order = (s: AppStatus) => STATUSES.findIndex((x) => x.key === s);

export function logOutreach(id: string, entry: Omit<OutreachEntry, "id" | "sentAt" | "replied">) {
  update(id, (a) => {
    const next: Application = {
      ...a,
      outreach: [{ ...entry, id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, sentAt: now(), replied: false }, ...a.outreach],
    };
    // Reaching out moves an early-stage application to "HR contacted".
    if (order(a.status) < order("hr_contacted")) {
      next.status = "hr_contacted";
      next.history = [...a.history, { status: "hr_contacted", at: now() }];
    }
    return next;
  });
}

export function toggleReplied(id: string, entryId: string) {
  update(id, (a) => ({ ...a, outreach: a.outreach.map((o) => (o.id === entryId ? { ...o, replied: !o.replied } : o)) }));
}

export function addMock(id: string, attempt: Omit<MockAttempt, "at">) {
  if (!read().some((a) => a.id === id)) return;
  update(id, (a) => ({ ...a, mocks: [...a.mocks, { ...attempt, at: now() }] }));
}

export function setNotes(id: string, notes: string) {
  update(id, (a) => ({ ...a, notes }));
}

export function removeApplication(id: string) {
  write(read().filter((a) => a.id !== id));
}
