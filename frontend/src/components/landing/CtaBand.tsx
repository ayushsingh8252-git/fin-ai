import Link from "next/link";
import { ArrowRight, BriefcaseBusiness } from "lucide-react";

/** Closing band above the footer: a soft "painted" dusk landscape made only
 * of CSS gradients and SVG hills (no imagery), fading up from the page. */
export default function CtaBand() {
  return (
    <section className="relative isolate overflow-hidden">
      <div
        aria-hidden
        className="absolute inset-0 -z-10"
        style={{
          background: [
            "linear-gradient(180deg, var(--fin-bg) 0%, rgba(248,245,239,0) 22%)",
            "radial-gradient(40% 35% at 22% 38%, rgba(214,190,240,0.75), transparent 70%)",
            "radial-gradient(45% 40% at 78% 30%, rgba(246,200,170,0.85), transparent 70%)",
            "radial-gradient(60% 45% at 50% 55%, rgba(250,214,180,0.9), transparent 75%)",
            "linear-gradient(180deg, #f3e6dc 20%, #f1c9a8 55%, #e9b48f 78%, #d9a67f 100%)",
          ].join(","),
        }}
      />
      <svg aria-hidden className="absolute bottom-0 left-0 -z-10 h-[46%] w-full" viewBox="0 0 1440 320" preserveAspectRatio="none">
        <path d="M0,170 C180,120 320,190 520,150 C720,110 860,180 1060,140 C1240,104 1340,150 1440,130 L1440,320 L0,320 Z" fill="#b9b48a" opacity="0.55" />
        <path d="M0,215 C160,180 340,240 560,205 C760,172 940,236 1140,200 C1280,176 1380,206 1440,196 L1440,320 L0,320 Z" fill="#8f9a68" opacity="0.7" />
        <path d="M0,262 C220,236 420,286 660,258 C880,232 1080,282 1300,256 C1370,248 1410,252 1440,250 L1440,320 L0,320 Z" fill="#6f7f4f" opacity="0.85" />
      </svg>

      <div className="mx-auto max-w-4xl px-6 py-28 text-center md:py-36">
        <h2 className="font-serif text-[clamp(2.6rem,6.5vw,4.6rem)] font-medium italic leading-[1.04] tracking-[-0.015em] text-zinc-900 [text-shadow:0_1px_24px_rgba(255,240,220,0.7)]">
          Job hunting,
          <br />
          minus the guesswork.
        </h2>
        <p className="mt-4 text-[16px] text-zinc-800">
          Free. No sign-in. Your first full report in about a minute.
        </p>
        <div className="mt-7 flex flex-wrap justify-center gap-3">
          <Link href="/students" className="fin-pill !h-12 !px-7 !text-[15px]">
            Build my first report <ArrowRight className="h-4 w-4" />
          </Link>
          <Link href="/hr" className="fin-pill-light !h-12 !px-6 !text-[15px]">
            <BriefcaseBusiness className="h-4 w-4" /> I&rsquo;m hiring
          </Link>
        </div>
      </div>
    </section>
  );
}
