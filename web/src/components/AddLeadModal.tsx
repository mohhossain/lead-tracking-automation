"use client";

import { useState, type FormEvent } from "react";
import { X } from "lucide-react";
import { createLead } from "@/lib/api";
import {
  SCALE_LABELS,
  WEBSITE_TYPE_LABELS,
  type Lead,
  type ScaleTier,
  type WebsiteType,
} from "@/lib/types";

interface AddLeadModalProps {
  onClose: () => void;
  onCreated: (lead: Lead) => void;
  onNotify: (msg: string) => void;
}

function extractDomain(url: string): string {
  try {
    const parsed = new URL(url.includes("://") ? url : `https://${url}`);
    return parsed.hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    return "";
  }
}

export function AddLeadModal({ onClose, onCreated, onNotify }: AddLeadModalProps) {
  const [businessName, setBusinessName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [website, setWebsite] = useState("");
  const [websiteType, setWebsiteType] = useState<WebsiteType>("own_domain");
  const [scaleTier, setScaleTier] = useState<ScaleTier>("small");
  const [primaryType, setPrimaryType] = useState("");
  const [fitScore, setFitScore] = useState(5);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!businessName.trim()) return;
    setSubmitting(true);
    try {
      const cleanSite = website.trim();
      const created = await createLead({
        business_name: businessName.trim(),
        contact_email: contactEmail.trim() || undefined,
        phone: phone.trim() || undefined,
        website: cleanSite || undefined,
        website_type: cleanSite ? websiteType : "none",
        domain: cleanSite && websiteType === "own_domain" ? extractDomain(cleanSite) : "",
        primary_type: primaryType.trim() || undefined,
        scale_tier: scaleTier,
        fit_score: fitScore,
        notes: notes.trim(),
        status: contactEmail.trim() ? "new" : "no_email",
      });
      onNotify(`Added ${created.business_name}.`);
      onCreated(created);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to create lead.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-black/75 backdrop-blur-[2px]" onClick={onClose} />
      <form
        onSubmit={handleSubmit}
        className="relative z-10 w-full max-w-lg space-y-4 rounded-xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Add Lead</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md p-1 text-zinc-400 hover:bg-zinc-900 hover:text-white"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <label className="block">
          <span className="mb-1 block text-xs text-zinc-400">Business Name *</span>
          <input
            required
            value={businessName}
            onChange={(e) => setBusinessName(e.target.value)}
            className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
          />
        </label>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Email</span>
            <input
              type="email"
              value={contactEmail}
              onChange={(e) => setContactEmail(e.target.value)}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Phone</span>
            <input
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            />
          </label>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Website URL</span>
            <input
              value={website}
              onChange={(e) => setWebsite(e.target.value)}
              placeholder="https://..."
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Website Type</span>
            <select
              value={websiteType}
              onChange={(e) => setWebsiteType(e.target.value as WebsiteType)}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            >
              {(Object.keys(WEBSITE_TYPE_LABELS) as WebsiteType[]).map((wt) => (
                <option key={wt} value={wt}>
                  {WEBSITE_TYPE_LABELS[wt]}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Category</span>
            <input
              value={primaryType}
              onChange={(e) => setPrimaryType(e.target.value)}
              placeholder="e.g. dentist"
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Scale</span>
            <select
              value={scaleTier}
              onChange={(e) => setScaleTier(e.target.value as ScaleTier)}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            >
              {(Object.keys(SCALE_LABELS) as ScaleTier[]).map((st) => (
                <option key={st} value={st}>
                  {SCALE_LABELS[st]}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs text-zinc-400">Fit (0-10)</span>
            <input
              type="number"
              min={0}
              max={10}
              value={fitScore}
              onChange={(e) => setFitScore(Math.max(0, Math.min(10, Number(e.target.value) || 0)))}
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
            />
          </label>
        </div>

        <label className="block">
          <span className="mb-1 block text-xs text-zinc-400">Notes</span>
          <textarea
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
          />
        </label>

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-md border border-zinc-800 px-4 py-2 text-sm text-zinc-300 hover:border-zinc-600 hover:text-white"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-md bg-white px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-zinc-200 disabled:opacity-50"
          >
            {submitting ? "Adding..." : "Add Lead"}
          </button>
        </div>
      </form>
    </div>
  );
}
