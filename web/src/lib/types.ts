export type LeadStatus =
  | "new"
  | "verified"
  | "no_email"
  | "drafted"
  | "approved"
  | "sent"
  | "replied"
  | "opted_out"
  | "bounced"
  | "skipped";

export type WebsiteType = "none" | "social_only" | "platform_page" | "own_domain";
export type ScaleTier = "micro" | "small" | "established" | "large_or_multi";

export const PIPELINE_STATUSES: LeadStatus[] = [
  "new",
  "no_email",
  "verified",
  "drafted",
  "approved",
  "sent",
  "replied",
];

export const CLOSED_STATUSES: LeadStatus[] = ["opted_out", "bounced", "skipped"];
export const ALL_STATUSES: LeadStatus[] = [...PIPELINE_STATUSES, ...CLOSED_STATUSES];

export const STATUS_META: Record<LeadStatus, { label: string; badge: string; dot: string }> = {
  new: { label: "New", badge: "bg-zinc-800 text-zinc-200 border-zinc-700", dot: "bg-zinc-400" },
  no_email: { label: "No Email", badge: "bg-zinc-900 text-zinc-400 border-zinc-800", dot: "bg-zinc-600" },
  verified: { label: "Verified", badge: "bg-sky-950/70 text-sky-300 border-sky-800/70", dot: "bg-sky-400" },
  drafted: { label: "Drafted", badge: "bg-amber-950/70 text-amber-300 border-amber-800/70", dot: "bg-amber-400" },
  approved: { label: "Approved", badge: "bg-emerald-950/70 text-emerald-300 border-emerald-700/70", dot: "bg-emerald-400" },
  sent: { label: "Sent", badge: "bg-indigo-950/70 text-indigo-300 border-indigo-800/70", dot: "bg-indigo-400" },
  replied: { label: "Replied", badge: "bg-white text-zinc-950 border-white", dot: "bg-white" },
  opted_out: { label: "Opted Out", badge: "bg-rose-950/60 text-rose-300 border-rose-900", dot: "bg-rose-400" },
  bounced: { label: "Bounced", badge: "bg-rose-950/60 text-rose-300 border-rose-900", dot: "bg-rose-500" },
  skipped: { label: "Skipped", badge: "bg-zinc-900 text-zinc-500 border-zinc-800", dot: "bg-zinc-700" },
};

export const WEBSITE_TYPE_LABELS: Record<WebsiteType, string> = {
  none: "No Site",
  social_only: "Social Only",
  platform_page: "Platform",
  own_domain: "Own Domain",
};

export const SCALE_LABELS: Record<ScaleTier, string> = {
  micro: "Micro",
  small: "Small",
  established: "Established",
  large_or_multi: "Large / Multi",
};

export interface Lead {
  id: number;
  place_id: string | null;
  domain: string | null;
  business_name: string;
  address: string | null;
  phone: string | null;
  website: string | null;
  website_type: WebsiteType;
  primary_type: string | null;
  business_status: string | null;
  rating: number | null;
  review_count: number;
  price_level: string | null;
  location_count_seen: number;
  has_ios_app: boolean;
  ios_app_url: string | null;
  has_android_app: boolean;
  android_app_url: string | null;
  tech_signals: string[];
  socials_json: Record<string, string>;
  scale_tier: ScaleTier;
  digital_gap_bucket: string;
  contact_email: string | null;
  email_source: string | null;
  mx_valid: boolean;
  summary: string;
  pain_points: string[];
  fit_score: number;
  subject: string;
  body: string;
  notes: string;
  status: LeadStatus;
  message_id: string | null;
  last_error: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  last_refreshed_at: string;
  sent_at: string | null;
}

export interface Stats {
  total: number;
  emailable: number;
  missing_email: number;
  has_app: number;
  no_site: number;
  avg_fit_score: number;
  demo_count: number;
  by_status: Record<LeadStatus, number>;
}

export interface LeadsResponse {
  total: number;
  count: number;
  leads: Lead[];
}

export interface LeadFilters {
  q?: string;
  status?: string;
  website_type?: string;
  scale_tier?: string;
  has_email?: "all" | "true" | "false";
  min_fit?: string;
  include_demo: boolean;
  sort_by: string;
  sort_dir: "asc" | "desc";
}

export interface LeadCreateInput {
  business_name: string;
  domain?: string;
  phone?: string;
  website?: string;
  website_type: WebsiteType;
  primary_type?: string;
  scale_tier: ScaleTier;
  contact_email?: string;
  fit_score: number;
  notes: string;
  status: LeadStatus;
}

export interface LeadUpdateInput {
  business_name?: string;
  phone?: string | null;
  website?: string | null;
  contact_email?: string | null;
  mx_valid?: boolean;
  fit_score?: number;
  scale_tier?: ScaleTier;
  subject?: string;
  body?: string;
  notes?: string;
  status?: LeadStatus;
}
