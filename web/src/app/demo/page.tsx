"use client";

import { Suspense, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";

type PresetKey = "trades" | "service";

const PRESETS: Record<
  PresetKey,
  {
    label: string;
    headline: string;
    steps: { title: string; detail: string }[];
  }
> = {
  trades: {
    label: "HVAC & Trades",
    headline: "Missed-call text-back, CRM routing, and quote follow-ups",
    steps: [
      {
        title: "1. Instant Capture",
        detail:
          "Web intake + missed-call SMS text-back logs every inquiry before a tech hangs up.",
      },
      {
        title: "2. AI Triage & CRM Stage",
        detail:
          "Separates emergency repairs, tune-ups, and replacements into your pipeline automatically.",
      },
      {
        title: "3. Automated Follow-Up & Reviews",
        detail:
          "Sends quote reminders, dispatch confirmations, and post-job review requests.",
      },
    ],
  },
  service: {
    label: "Local Services",
    headline: "Lead tracking, booking handoff, and reactivation workflows",
    steps: [
      {
        title: "1. Unified Inbox",
        detail:
          "Combines form submissions, calls, and referrals into one owner view.",
      },
      {
        title: "2. Pipeline Accountability",
        detail:
          "Flags stalled estimates so high-value prospects do not go cold.",
      },
      {
        title: "3. Repeat Client Loop",
        detail:
          "Triggers seasonal check-ins and referral prompts after completed work.",
      },
    ],
  },
};

function DemoContent() {
  const params = useSearchParams();
  const company = params.get("co") || "Your Business";
  const leadId = params.get("lead");
  const [preset, setPreset] = useState<PresetKey>("trades");

  const active = useMemo(() => PRESETS[preset], [preset]);
  const bookingUrl =
    process.env.NEXT_PUBLIC_BOOKING_URL ||
    "https://calendar.app.google/your_schedule_id";

  return (
    <main className="mx-auto max-w-3xl px-6 py-14 text-zinc-900">
      <p className="text-xs font-semibold uppercase tracking-widest text-zinc-500">
        Omnas Labs Walkthrough{leadId ? ` · Ref #${leadId}` : ""}
      </p>
      <h1 className="mt-2 text-3xl font-semibold tracking-tight">
        Operating system preview for {company}
      </h1>
      <p className="mt-3 text-sm text-zinc-600">
        {active.headline}. Built around your existing workflow rather than a
        standalone brochure site.
      </p>

      <div className="mt-6 flex gap-2">
        {(Object.keys(PRESETS) as PresetKey[]).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setPreset(key)}
            className={`rounded-md border px-3.5 py-1.5 text-sm font-medium ${
              preset === key
                ? "border-zinc-900 bg-zinc-900 text-white"
                : "border-zinc-300 bg-white text-zinc-800"
            }`}
          >
            {PRESETS[key].label}
          </button>
        ))}
      </div>

      <div className="mt-8 grid gap-4">
        {active.steps.map((step) => (
          <div
            key={step.title}
            className="rounded-lg border border-zinc-200 bg-white p-5 shadow-xs"
          >
            <h2 className="text-base font-semibold text-zinc-900">
              {step.title}
            </h2>
            <p className="mt-1.5 text-sm text-zinc-600">{step.detail}</p>
          </div>
        ))}
      </div>

      <div className="mt-8 flex flex-wrap gap-3">
        <a
          href={bookingUrl}
          target="_blank"
          rel="noreferrer"
          className="rounded-md bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white"
        >
          Book 15-Min Call
        </a>
        <a
          href="https://omnaslabs.com"
          className="rounded-md border border-zinc-300 bg-white px-4 py-2.5 text-sm font-medium text-zinc-900"
        >
          omnaslabs.com
        </a>
      </div>
    </main>
  );
}

export default function DemoPage() {
  return (
    <Suspense
      fallback={<div className="p-10 text-sm text-zinc-500">Loading demo...</div>}
    >
      <DemoContent />
    </Suspense>
  );
}