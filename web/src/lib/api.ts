import type {
  Lead,
  LeadCreateInput,
  LeadFilters,
  LeadsResponse,
  LeadStatus,
  LeadUpdateInput,
  Stats,
} from "./types";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) message = String(data.detail);
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export function fetchStats(includeDemo: boolean): Promise<Stats> {
  return request<Stats>(`/stats?include_demo=${includeDemo}`);
}

export function fetchLeads(filters: LeadFilters): Promise<LeadsResponse> {
  const params = new URLSearchParams();
  if (filters.q?.trim()) params.set("q", filters.q.trim());
  if (filters.status) params.set("status", filters.status);
  if (filters.website_type) params.set("website_type", filters.website_type);
  if (filters.scale_tier) params.set("scale_tier", filters.scale_tier);
  if (filters.has_email === "true") params.set("has_email", "true");
  if (filters.has_email === "false") params.set("has_email", "false");
  if (filters.min_fit) params.set("min_fit", filters.min_fit);
  params.set("include_demo", String(filters.include_demo));
  params.set("sort_by", filters.sort_by);
  params.set("sort_dir", filters.sort_dir);
  params.set("limit", "1000");

  return request<LeadsResponse>(`/leads?${params.toString()}`);
}

export function createLead(payload: LeadCreateInput): Promise<Lead> {
  return request<Lead>("/leads", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateLead(id: number, payload: LeadUpdateInput): Promise<Lead> {
  return request<Lead>(`/leads/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function bulkUpdateStatus(
  ids: number[],
  status: LeadStatus
): Promise<{ updated: number; status: LeadStatus }> {
  return request("/leads/bulk-status", {
    method: "POST",
    body: JSON.stringify({ ids, status }),
  });
}

export function deleteLead(id: number): Promise<{ deleted: number }> {
  return request(`/leads/${id}`, { method: "DELETE" });
}

export function deleteDemoLeads(): Promise<{ deleted: number }> {
  return request("/leads/demo", { method: "DELETE" });
}

export function addSuppression(
  value: string,
  reason = "manual_ui"
): Promise<{ value: string; updated_leads: number }> {
  return request("/suppression", {
    method: "POST",
    body: JSON.stringify({ value, reason, update_matching_leads: true }),
  });
}
