import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "For Students — Fin AI",
  description: "Practice a mock interview for a real job with AI feedback. Free, no sign-in.",
};

/** Lives outside the (products) route group on purpose: that group's layout
 * wraps every page in ProductGate (Google sign-in). The Students page is an
 * open demo — no account, ever — so it must never be inside that gate. */
export default function StudentsLayout({ children }: { children: React.ReactNode }) {
  return children;
}
