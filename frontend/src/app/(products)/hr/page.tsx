import Link from "next/link";
import type { Metadata } from "next";
import { ArrowRight, Radar } from "lucide-react";
import { PRODUCT_GROUPS } from "@/components/layout/products";

export const metadata: Metadata = {
  title: "For HR — Fin AI",
  description: "Every Fin AI HR module in one place.",
};

const FEATURED_HREF = "/command-center";

/** "For HR" hub: every HR module on one page, grouped exactly as the product
 * menu is (components/layout/products.ts is the single source of truth), so
 * a visitor sees the whole toolset without hunting through cards. */
export default function HrHubPage() {
  const groups = PRODUCT_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => i.href !== FEATURED_HREF) }));

  return (
    <main className="min-h-[calc(100vh-3.5rem)] bg-zinc-50">
      <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
        <p className="text-xs font-semibold uppercase tracking-wider text-blue-600">For HR</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight text-zinc-900 sm:text-3xl">Your HR workspace</h1>
        <p className="mt-2 max-w-2xl text-sm text-zinc-600">
          Every module in one place — open any of them to try it with real AI. Start with the Command Center if
          you&rsquo;d rather just describe what you need in plain words.
        </p>

        <Link
          href={FEATURED_HREF}
          className="group mt-7 flex flex-col gap-4 rounded-2xl border border-blue-200 bg-white p-5 shadow-sm transition hover:border-blue-300 hover:shadow-md sm:flex-row sm:items-center"
        >
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">
            <Radar className="h-5 w-5" />
          </span>
          <span className="flex-1">
            <span className="block text-base font-semibold text-zinc-900">HR Command Center</span>
            <span className="block text-sm text-zinc-600">
              Type a task like &ldquo;screen these resumes for a backend role&rdquo; — the AI plans it and runs the right modules.
            </span>
          </span>
          <span className="inline-flex items-center gap-1 text-sm font-semibold text-blue-600">
            Open <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
          </span>
        </Link>

        <div className="mt-10 space-y-9">
          {groups.map((group) => (
            <section key={group.title} aria-labelledby={`hr-${group.title}`}>
              <h2 id={`hr-${group.title}`} className="text-[13px] font-semibold uppercase tracking-wide text-zinc-500">
                {group.title}
              </h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {group.items.map(({ href, label, icon: Icon, description }) => (
                  <Link
                    key={href}
                    href={href}
                    className="group flex items-start gap-3 rounded-xl border border-zinc-200 bg-white p-4 transition hover:border-zinc-300 hover:shadow-sm"
                  >
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-zinc-100 text-zinc-600 group-hover:bg-blue-50 group-hover:text-blue-600">
                      <Icon className="h-4.5 w-4.5" />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-sm font-semibold text-zinc-900">{label}</span>
                      <span className="block text-[13px] text-zinc-500">{description}</span>
                    </span>
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>
    </main>
  );
}
