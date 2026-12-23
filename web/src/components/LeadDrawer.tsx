"use client";

import { useEffect, useState } from "react";
import {
  Ban,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Globe,
  Mail,
  MapPin,
  Phone,
  Smartphone,
  Star,
  Trash2,
  X,
} from "lucide-react";
import { addSuppression, deleteLead, updateLead } from "@/lib/api";
import {
  ALL_STATUSES,
  SCALE_LABELS,
  STATUS_META,
  WEBSITE_TYPE_LABELS,
  type Lead,
  type LeadStatus,
  type ScaleTier,
} from "@/lib/types";

interface LeadDrawerProps {
  lead: Lead;
  onClose: () => void;
  onUpdated: (lead: Lead) => void;
  onDeleted: (id: number) => void;
  onSuppressed: () => void;
  onNotify: (msg: string) => void;
}

export function LeadDrawer({
  lead,
  onClose,
  onUpdated,
  onDeleted,
  onSuppressed,
  onNotify,
}: LeadDrawerProps) {
  const [status, setStatus] = useState<LeadStatus>(lead.status);
  const [fitScore, setFitScore] = useState<number>(lead.fit_score);
  const [scaleTier, setScaleTier] = useState<ScaleTier>(lead.scale_tier);
  const [contactEmail, setContactEmail] = useState<string>(lead.contact_email ?? "");
  const [phone, setPhone] = useState<string>(lead.phone ?? "");
  const [subject, setSubject] = useState<string>(lead.subject ?? "");
  const [body, setBody] = useState<string>(lead.body ?? "");
  const [notes, setNotes] = useState<string>(lead.notes ?? "");
  const [saving, setSaving] = useState(false);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const copyText = async (label: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedField(label);
      setTimeout(() => setCopiedField(null), 1500);
    } catch {
      onNotify("Could not copy to clipboard.");
    }
  };

  const handleSave = async (overrideStatus?: LeadStatus) => {
    setSaving(true);
    try {
      const nextStatus = overrideStatus ?? status;
      const updated = await updateLead(lead.id, {
        status: nextStatus,
        fit_score: fitScore,
        scale_tier: scaleTier,
        contact_email: contactEmail.trim() || null,
        phone: phone.trim() || null,
        subject,
        body,
        notes,
      });
      setStatus(updated.status);
      onUpdated(updated);
      if (overrideStatus === "approved" && (!updated.contact_email || !updated.mx_valid)) {
        onNotify("Approved, but no MX-valid email yet — mailer will skip it.");
      } else {
        onNotify(overrideStatus === "approved" ? "Draft saved & approved." : "Lead saved.");
      }
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to save lead.");
    } finally {
      setSaving(false);
    }
  };

  const handleSuppress = async (value: string) => {
    if (!window.confirm(`Add "${value}" to suppression list and mark matching leads opted out?`)) {
      return;
    }
    setSaving(true);
    try {
      const res = await addSuppression(value);
      onNotify(`Suppressed ${res.value} (${res.updated_leads} updated).`);
      onSuppressed();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to suppress.");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Permanently delete "${lead.business_name}"?`)) return;
    setSaving(true);
    try {
      await deleteLead(lead.id);
      onNotify(`Deleted ${lead.business_name}.`);
      onDeleted(lead.id);
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Failed to delete lead.");
    } finally {
      setSaving(false);
    }
  };

  const socialEntries = Object.entries(lead.socials_json || {});

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-black/70 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-zinc-800 bg-zinc-950 text-zinc-100 shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-zinc-800 px-6 py-5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="truncate text-lg font-semibold tracking-tight text-white">
                {lead.business_name}
              </h2>
              {lead.is_demo && (
                <span className="rounded border border-zinc-700 bg-zinc-900 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-zinc-400">
                  Demo
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-zinc-400">
              {lead.primary_type && (
                <span className="capitalize">{lead.primary_type.replaceAll("_", " ")}</span>
              )}
              {lead.rating !== null && (
                <span className="inline-flex items-center gap-1 text-zinc-300">
                  <Star className="h-3 w-3 fill-zinc-300 text-zinc-300" />
                  {lead.rating.toFixed(1)} ({lead.review_count})
                </span>
              )}
              {lead.location_count_seen > 1 && (
                <span>{lead.location_count_seen} locations</span>
              )}
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-md border border-zinc-800 p-1.5 text-zinc-400 hover:border-zinc-600 hover:text-white"
            aria-label="Close drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {/* Status / Fit / Scale controls */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block">
              <span className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Status
              </span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as LeadStatus)}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
              >
                {ALL_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {STATUS_META[s].label}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Scale Tier
              </span>
              <select
                value={scaleTier}
                onChange={(e) => setScaleTier(e.target.value as ScaleTier)}
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
              >
                {(Object.keys(SCALE_LABELS) as ScaleTier[]).map((t) => (
                  <option key={t} value={t}>
                    {SCALE_LABELS[t]}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="mb-1 block text-[11px] font-medium uppercase tracking-wider text-zinc-400">
                Fit Score (0-10)
              </span>
              <input
                type="number"
                min={0}
                max={10}
                value={fitScore}
                onChange={(e) =>
                  setFitScore(Math.max(0, Math.min(10, Number(e.target.value) || 0)))
                }
                className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white focus:border-white focus:outline-none"
              />
            </label>
          </div>

          {/* Contact */}
          <section className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-900/40 p-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Contact & Presence
            </h3>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <div className="mb-1 flex items-center justify-between text-xs text-zinc-400">
                  <span className="inline-flex items-center gap-1">
                    <Mail className="h-3.5 w-3.5" /> Email
                  </span>
                  {contactEmail && (
                    <span
                      className={`text-[10px] font-medium uppercase ${
                        lead.mx_valid ? "text-emerald-400" : "text-amber-400"
                      }`}
                    >
                      {lead.mx_valid ? "MX Valid" : "Unverified"}
                    </span>
                  )}
                </div>
                <div className="flex gap-1.5">
                  <input
                    type="email"
                    value={contactEmail}
                    onChange={(e) => setContactEmail(e.target.value)}
                    placeholder="No email found"
                    className="min-w-0 flex-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
                  />
                  {contactEmail && (
                    <button
                      type="button"
                      onClick={() => copyText("email", contactEmail)}
                      className="rounded-md border border-zinc-800 bg-zinc-950 px-2 text-zinc-400 hover:border-zinc-600 hover:text-white"
                      title="Copy email"
                    >
                      {copiedField === "email" ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}
                </div>
                {lead.email_source && (
                  <p className="mt-1 text-[11px] text-zinc-500">Source: {lead.email_source}</p>
                )}
              </div>

              <div>
                <div className="mb-1 flex items-center gap-1 text-xs text-zinc-400">
                  <Phone className="h-3.5 w-3.5" /> Phone
                </div>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="No phone"
                    className="min-w-0 flex-1 rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
                  />
                  {phone && (
                    <button
                      type="button"
                      onClick={() => copyText("phone", phone)}
                      className="rounded-md border border-zinc-800 bg-zinc-950 px-2 text-zinc-400 hover:border-zinc-600 hover:text-white"
                      title="Copy phone"
                    >
                      {copiedField === "phone" ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}
                </div>
              </div>
            </div>

            <div className="space-y-1.5 pt-1 text-xs text-zinc-300">
              <div className="flex flex-wrap items-center gap-2">
                <Globe className="h-3.5 w-3.5 text-zinc-500" />
                <span className="rounded border border-zinc-800 bg-zinc-950 px-2 py-0.5 text-[11px] text-zinc-300">
                  {WEBSITE_TYPE_LABELS[lead.website_type]}
                </span>
                {lead.website ? (
                  <a
                    href={lead.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 truncate text-zinc-200 underline decoration-zinc-600 underline-offset-2 hover:text-white"
                  >
                    {lead.website.replace(/^https?:\/\//, "")}
                    <ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                ) : (
                  <span className="text-zinc-500">None listed</span>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Smartphone className="h-3.5 w-3.5 text-zinc-500" />
                {lead.has_ios_app && lead.ios_app_url ? (
                  <a
                    href={lead.ios_app_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-[11px] text-white hover:border-white"
                  >
                    iOS App <ExternalLink className="h-2.5 w-2.5" />
                  </a>
                ) : (
                  <span className="text-zinc-500">No iOS</span>
                )}
                <span className="text-zinc-700">/</span>
                {lead.has_android_app && lead.android_app_url ? (
                  <a
                    href={lead.android_app_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-[11px] text-white hover:border-white"
                  >
                    Android App <ExternalLink className="h-2.5 w-2.5" />
                  </a>
                ) : (
                  <span className="text-zinc-500">No Android</span>
                )}
              </div>

              {lead.address && (
                <div className="flex items-start gap-2 text-zinc-400">
                  <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  <span>{lead.address}</span>
                </div>
              )}

              {socialEntries.length > 0 && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {socialEntries.map(([network, url]) => (
                    <a
                      key={network}
                      href={url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded border border-zinc-800 px-2 py-0.5 text-[11px] capitalize text-zinc-300 hover:border-zinc-500 hover:text-white"
                    >
                      {network} <ExternalLink className="h-2.5 w-2.5" />
                    </a>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Audit & Signals */}
          <section className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-900/40 p-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Audit & Tech Signals
              </h3>
              <span className="text-[11px] text-zinc-500">
                {lead.digital_gap_bucket.replaceAll("_", " ")}
              </span>
            </div>

            {lead.summary ? (
              <p className="text-sm leading-relaxed text-zinc-200">{lead.summary}</p>
            ) : (
              <p className="text-xs text-zinc-500">No summary extracted yet.</p>
            )}

            {lead.tech_signals.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {lead.tech_signals.map((tech) => (
                  <span
                    key={tech}
                    className="rounded border border-zinc-700 bg-zinc-950 px-2 py-0.5 font-mono text-[11px] text-zinc-300"
                  >
                    {tech}
                  </span>
                ))}
              </div>
            )}

            {lead.pain_points.length > 0 && (
              <ul className="list-disc space-y-1 pl-4 text-xs text-zinc-300">
                {lead.pain_points.map((gap, i) => (
                  <li key={i}>{gap}</li>
                ))}
              </ul>
            )}
          </section>

          {/* Outreach Draft */}
          <section className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Outreach Draft
              </h3>
              {lead.sent_at && (
                <span className="text-[11px] text-zinc-500">Sent: {lead.sent_at}</span>
              )}
            </div>
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Email subject line"
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
            <textarea
              rows={7}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Plain-text email body (signature and opt-out footer are added automatically by the mailer)"
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm leading-relaxed text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
          </section>

          {/* Notes */}
          <section className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Internal Notes
            </h3>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Call notes, follow-up date, owner name..."
              className="w-full rounded-md border border-zinc-800 bg-zinc-900 px-3 py-2 text-sm text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
          </section>

          {lead.last_error && (
            <div className="rounded-md border border-rose-900 bg-rose-950/40 p-3 text-xs text-rose-300">
              <strong className="font-semibold">Last error:</strong> {lead.last_error}
            </div>
          )}

          {/* Suppression & Delete */}
          <section className="flex flex-wrap items-center gap-2 border-t border-zinc-800 pt-4">
            {contactEmail.trim() && (
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSuppress(contactEmail.trim())}
                className="inline-flex items-center gap-1.5 rounded-md border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-400 hover:border-rose-800 hover:text-rose-300 disabled:opacity-50"
              >
                <Ban className="h-3.5 w-3.5" /> Suppress Email
              </button>
            )}
            {lead.domain && (
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSuppress(lead.domain!)}
                className="inline-flex items-center gap-1.5 rounded-md border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-400 hover:border-rose-800 hover:text-rose-300 disabled:opacity-50"
              >
                <Ban className="h-3.5 w-3.5" /> Suppress Domain
              </button>
            )}
            <button
              type="button"
              disabled={saving}
              onClick={handleDelete}
              className="ml-auto inline-flex items-center gap-1.5 rounded-md border border-zinc-800 px-2.5 py-1.5 text-xs text-rose-400 hover:border-rose-700 hover:bg-rose-950/50 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" /> Delete
            </button>
          </section>
        </div>

        {/* Sticky footer */}
        <div className="flex items-center justify-end gap-2.5 border-t border-zinc-800 bg-zinc-950 px-6 py-4">
          <button
            type="button"
            disabled={saving}
            onClick={() => handleSave()}
            className="rounded-md border border-zinc-700 bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:border-white disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save Changes"}
          </button>
          {status !== "approved" && status !== "sent" && status !== "replied" && (
            <button
              type="button"
              disabled={saving}
              onClick={() => handleSave("approved")}
              className="inline-flex items-center gap-1.5 rounded-md bg-white px-4 py-2 text-sm font-semibold text-zinc-950 hover:bg-zinc-200 disabled:opacity-50"
            >
              <CheckCircle2 className="h-4 w-4" /> Save & Approve
            </button>
          )}
        </div>
      </aside>
    </div>
  );
}
