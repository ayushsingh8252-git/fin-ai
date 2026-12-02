"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BriefcaseBusiness, GraduationCap } from "lucide-react";
import { cn } from "@/lib/utils";

export const HR_HOME = "/hr";
export const STUDENTS_HOME = "/students";

export type Audience = "hr" | "students";

export const audienceFor = (pathname: string | null): Audience | null =>
  !pathname || pathname === "/" ? null : pathname.startsWith(STUDENTS_HOME) ? "students" : "hr";

/** "For HR | For Students" switch, in the design system's pill-tab style
 * (active = solid ink). Each half is a plain link to that audience's hub,
 * so it works without JS state and survives refresh / sharing a URL. On the
 * landing page neither half is highlighted. */
export function AudienceSwitch({ className, size = "sm" }: { className?: string; size?: "sm" | "md" }) {
  const active = audienceFor(usePathname());
  const items = [
    { key: "hr" as const, href: HR_HOME, label: "For HR", icon: BriefcaseBusiness },
    { key: "students" as const, href: STUDENTS_HOME, label: "For Students", icon: GraduationCap },
  ];
  return (
    <nav
      aria-label="Choose workspace"
      className={cn("inline-flex items-center gap-0.5 rounded-full bg-zinc-100 p-1 shadow-[inset_0_0_0_1px_var(--fin-line)]", className)}
    >
      {items.map(({ key, href, label, icon: Icon }) => {
        const on = active === key;
        return (
          <Link
            key={key}
            href={href}
            aria-current={on ? "page" : undefined}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full font-medium transition-colors",
              size === "md" ? "h-9 px-4 text-[13px]" : "h-7 px-3 text-[12px]",
              on ? "bg-zinc-900 text-white shadow-[inset_0_-2px_0_var(--fin-gold)]" : "text-zinc-600 hover:bg-white hover:text-zinc-900",
            )}
          >
            <Icon className={cn("h-3.5 w-3.5", on ? (key === "hr" ? "text-blue-300" : "text-emerald-300") : "text-zinc-400")} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
