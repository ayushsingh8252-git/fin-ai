import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import AIAssistantWidget from "@/components/ai-assistant/AIAssistantWidget";
import CookieConsent from "@/components/CookieConsent";
import { AUTH_GATE_ENABLED, AuthProvider } from "@/contexts/AuthContext";
import AuthHeaderBar from "@/components/auth/AuthHeaderBar";

// Fonts are bundled from src/app/fonts instead of next/font/google: the
// Docker build here can't reliably reach fonts.gstatic.com, and one failed
// font fetch fails the whole `next build`. Inter is the variable-weight file,
// so this one woff2 covers every weight (300–900) the UI uses.
const inter = localFont({
  src: "./fonts/Inter-Variable-latin.woff2",
  variable: "--font-inter",
  weight: "300 900",
  style: "normal",
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
});

// Display serif for the landing footer wordmark (Tailwind `font-serif`).
// Bundled locally rather than via next/font/google: Docker builds here can't
// reach fonts.gstatic.com, and a failed fetch fails the whole `next build`.
const displaySerif = localFont({
  src: "./fonts/InstrumentSerif-Regular-latin.woff2",
  variable: "--font-display-serif",
  weight: "400",
  style: "normal",
  fallback: ["Georgia", "serif"],
});

// Fin AI design system type (see globals.css "Fin design system"): DM Sans
// for UI text, EB Garamond for display headings (italic for accent words),
// JetBrains Mono for small labels. All variable-weight, bundled locally.
const dmSans = localFont({
  src: "./fonts/DMSans-normal-latin.woff2",
  variable: "--font-dm-sans",
  weight: "300 800",
  style: "normal",
  fallback: ["system-ui", "Segoe UI", "Arial", "sans-serif"],
});

const garamond = localFont({
  src: [
    { path: "./fonts/EBGaramond-normal-latin.woff2", weight: "400 800", style: "normal" },
    { path: "./fonts/EBGaramond-italic-latin.woff2", weight: "400 800", style: "italic" },
  ],
  variable: "--font-garamond",
  fallback: ["Georgia", "Times New Roman", "serif"],
});

const jetbrainsMono = localFont({
  src: "./fonts/JetBrainsMono-normal-latin.woff2",
  variable: "--font-jetbrains",
  weight: "400 600",
  style: "normal",
  fallback: ["ui-monospace", "Consolas", "monospace"],
});

export const metadata: Metadata = {
  title: "Fin AI — Enterprise AI Agent Orchestration Platform",
  description:
    "Fin AI automates enterprise policy extraction, orchestrates autonomous multi-agent reasoning, indexes document vectors with hybrid RAG, and executes deterministic actions across your organization.",
  openGraph: {
    title: "Fin AI — Enterprise AI Agent Orchestration Platform",
    description:
      "Automate complex enterprise workflows with autonomous AI agents. Hybrid RAG, voice biometrics, fraud detection, and multi-agent orchestration — all in one platform.",
    siteName: "Fin AI",
  },
  twitter: {
    card: "summary_large_image",
    title: "Fin AI — Enterprise AI Agent Orchestration Platform",
    description: "Autonomous multi-agent reasoning and enterprise orchestration by Fin AI.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${inter.variable} ${displaySerif.variable} ${dmSans.variable} ${garamond.variable} ${jetbrainsMono.variable} antialiased`}
      data-scroll-behavior="smooth"
    >
      <body className="min-h-screen bg-[var(--fin-bg)] text-zinc-900 selection:bg-blue-500/20 font-sans">
        <AuthProvider>
          {AUTH_GATE_ENABLED && <AuthHeaderBar />}
          {children}
          <AIAssistantWidget />
          <CookieConsent />
        </AuthProvider>
      </body>
    </html>
  );
}
