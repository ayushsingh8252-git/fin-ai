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

/** "For HR | For Students" segmented switch. Each half is a plain link to
 * that audience's one-page hub, so it works without JS state and survives
 * refresh / sharing a URL. On the landing page neither half is highlighted. */
export function AudienceSwitch({ className, size = "sm" }: { className?: string; size?: "sm" | "md" }) {
  const active = audienceFor(usePathname());
  const items = [
    { key: "hr" as const, href: HR_HOME, label: "For HR", icon: BriefcaseBusiness },
    { key: "students" as const, href: STUDENTS_HOME, label: "For Students", icon: GraduationCap },
  ];
  return (
    <nav
      aria-label="Choose workspace"
      className={cn("inline-flex items-center rounded-lg border border-zinc-200 bg-zinc-100/80 p-0.5", className)}
    >
      {items.map(({ key, href, label, icon: Icon }) => {
        const on = active === key;
        return (
          <Link
            key={key}
            href={href}
            aria-current={on ? "page" : undefined}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md font-semibold transition-colors",
              size === "md" ? "h-9 px-3.5 text-[13px]" : "h-7 px-2.5 text-[12px]",
              on ? "bg-white text-zinc-900 shadow-sm" : "text-zinc-600 hover:text-zinc-900",
            )}
          >
            <Icon className={cn("h-3.5 w-3.5", on ? (key === "hr" ? "text-blue-600" : "text-emerald-600") : "text-zinc-400")} />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
