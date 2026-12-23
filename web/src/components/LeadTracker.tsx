"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Kanban,
  List,
  Plus,
  RefreshCw,
  Search,
  Star,
  Trash2,
} from "lucide-react";
import {
  bulkUpdateStatus,
  deleteDemoLeads,
  fetchLeads,
  fetchStats,
  updateLead,
} from "@/lib/api";
import {
  ALL_STATUSES,
  CLOSED_STATUSES,
  PIPELINE_STATUSES,
  SCALE_LABELS,
  STATUS_META,
  WEBSITE_TYPE_LABELS,
  type Lead,
  type LeadStatus,
  type ScaleTier,
  type Stats,
  type WebsiteType,
} from "@/lib/types";
import { AddLeadModal } from "./AddLeadModal";
import { LeadDrawer } from "./LeadDrawer";

export function LeadTracker() {
  const [view, setView] = useState<"list" | "kanban">("list");
  const [showClosed, setShowClosed] = useState(false);
  const [includeDemo, setIncludeDemo] = useState(true);

  const [searchInput, setSearchInput] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [websiteFilter, setWebsiteFilter] = useState("");
  const [scaleFilter, setScaleFilter] = useState("");
  const [hasEmailFilter, setHasEmailFilter] = useState<"all" | "true" | "false">("all");
  const [minFit, setMinFit] = useState("");
  const [sortBy, setSortBy] = useState("fit_score");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const [stats, setStats] = useState<Stats | null>(null);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [activeLead, setActiveLead] = useState<Lead | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [draggedId, setDraggedId] = useState<number | null>(null);
  const [dragOverStatus, setDragOverStatus] = useState<LeadStatus | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  const notify = useCallback((msg: string) => {
    setToast(msg);
  }, []);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(searchInput), 250);
    return () => clearTimeout(t);
  }, [searchInput]);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [statsRes, leadsRes] = await Promise.all([
        fetchStats(includeDemo),
        fetchLeads({
          q: debouncedQ,
          status: statusFilter,
          website_type: websiteFilter,
          scale_tier: scaleFilter,
          has_email: hasEmailFilter,
          min_fit: minFit,
          include_demo: includeDemo,
          sort_by: sortBy,
          sort_dir: sortDir,
        }),
      ]);
      setStats(statsRes);
      setLeads(leadsRes.leads);
      setTotal(leadsRes.total);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not reach API. Confirm uvicorn is running on port 8000."
      );
    } finally {
      setLoading(false);
    }
  }, [
    includeDemo,
    debouncedQ,
    statusFilter,
    websiteFilter,
    scaleFilter,
    hasEmailFilter,
    minFit,
    sortBy,
    sortDir,
  ]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const visibleColumns = useMemo(
    () => (showClosed ? [...PIPELINE_STATUSES, ...CLOSED_STATUSES] : PIPELINE_STATUSES),
    [showClosed]
  );

  const groupedByStatus = useMemo(() => {
    const map = new Map<LeadStatus, Lead[]>();
    for (const s of ALL_STATUSES) map.set(s, []);
    for (const l of leads) {
      map.get(l.status)?.push(l);
    }
    return map;
  }, [leads]);

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const toggleSelectAll = () => {
    if (selectedIds.size === leads.length && leads.length > 0) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(leads.map((l) => l.id)));
    }
  };

  const handleBulkStatus = async (status: LeadStatus) => {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    try {
      const res = await bulkUpdateStatus(ids, status);
      setSelectedIds(new Set());
      notify(`Moved ${res.updated} lead(s) to ${STATUS_META[status].label}.`);
      await loadData();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Bulk update failed.");
    }
  };

  const handleQuickStatus = async (lead: Lead, nextStatus: LeadStatus) => {
    if (lead.status === nextStatus) return;
    const previous = leads;
    setLeads((curr) => curr.map((l) => (l.id === lead.id ? { ...l, status: nextStatus } : l)));
    try {
      await updateLead(lead.id, { status: nextStatus });
      if (nextStatus === "approved" && (!lead.contact_email || !lead.mx_valid)) {
        notify(`${lead.business_name} approved (no MX-valid email yet — mailer will skip it).`);
      } else {
        notify(`${lead.business_name} -> ${STATUS_META[nextStatus].label}`);
      }
      const nextStats = await fetchStats(includeDemo);
      setStats(nextStats);
    } catch (err) {
      setLeads(previous);
      notify(err instanceof Error ? err.message : "Status update failed.");
    }
  };

  const handleClearDemo = async () => {
    if (!window.confirm("Delete all demo leads? Real leads will stay untouched.")) return;
    try {
      const res = await deleteDemoLeads();
      setActiveLead((curr) => (curr?.is_demo ? null : curr));
      notify(`Deleted ${res.deleted} demo lead(s).`);
      await loadData();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to clear demo leads.");
    }
  };

  const resetFilters = () => {
    setSearchInput("");
    setDebouncedQ("");
    setStatusFilter("");
    setWebsiteFilter("");
    setScaleFilter("");
    setHasEmailFilter("all");
    setMinFit("");
  };

  const hasActiveFilters = Boolean(
    debouncedQ || statusFilter || websiteFilter || scaleFilter || hasEmailFilter !== "all" || minFit
  );

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100">
      {/* Top Header */}
      <header className="sticky top-0 z-30 border-b border-zinc-800 bg-zinc-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-white text-xs font-black tracking-tighter text-zinc-950">
              OL
            </div>
            <div>
              <h1 className="text-sm font-semibold tracking-tight text-white">
                Omnas Labs <span className="font-normal text-zinc-500">/ Lead Tracker</span>
              </h1>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Demo controls */}
            {stats && stats.demo_count > 0 && (
              <div className="flex items-center overflow-hidden rounded-md border border-zinc-800 text-xs">
                <button
                  type="button"
                  onClick={() => setIncludeDemo((v) => !v)}
                  className={`px-2.5 py-1.5 transition ${
                    includeDemo
                      ? "bg-zinc-900 text-zinc-200 hover:bg-zinc-800"
                      : "bg-zinc-950 text-zinc-500 hover:text-zinc-300"
                  }`}
                >
                  {includeDemo ? `Demo: On (${stats.demo_count})` : "Demo: Hidden"}
                </button>
                <button
                  type="button"
                  onClick={handleClearDemo}
                  title="Delete all demo rows"
                  className="border-l border-zinc-800 bg-zinc-950 px-2 py-1.5 text-zinc-500 hover:text-rose-400"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            {/* View Toggle */}
            <div className="flex items-center rounded-md border border-zinc-800 bg-zinc-900 p-0.5 text-xs">
              <button
                type="button"
                onClick={() => setView("list")}
                className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition ${
                  view === "list" ? "bg-white text-zinc-950" : "text-zinc-400 hover:text-white"
                }`}
              >
                <List className="h-3.5 w-3.5" /> List
              </button>
              <button
                type="button"
                onClick={() => setView("kanban")}
                className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 font-medium transition ${
                  view === "kanban" ? "bg-white text-zinc-950" : "text-zinc-400 hover:text-white"
                }`}
              >
                <Kanban className="h-3.5 w-3.5" /> Kanban
              </button>
            </div>

            <button
              type="button"
              onClick={() => void loadData()}
              className="rounded-md border border-zinc-800 bg-zinc-900 p-2 text-zinc-400 hover:border-zinc-600 hover:text-white"
              title="Refresh"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            </button>

            <button
              type="button"
              onClick={() => setShowAddModal(true)}
              className="inline-flex items-center gap-1.5 rounded-md bg-white px-3 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-zinc-200"
            >
              <Plus className="h-3.5 w-3.5" /> Add Lead
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1600px] space-y-5 px-4 py-5 sm:px-6">
        {/* Error Banner */}
        {error && (
          <div className="rounded-lg border border-rose-900 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">
            <strong className="font-semibold">API error:</strong> {error}. Make sure{" "}
            <code className="rounded bg-rose-950 px-1.5 py-0.5 text-xs">
              uvicorn api:app --reload --port 8000
            </code>{" "}
            is running in your first terminal tab.
          </div>
        )}

        {/* Stats Bar */}
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {[
            { label: "Total Leads", value: stats?.total ?? "—" },
            { label: "Emailable (MX)", value: stats?.emailable ?? "—", accent: "text-emerald-400" },
            { label: "Missing Email", value: stats?.missing_email ?? "—", accent: "text-zinc-400" },
            { label: "No Website", value: stats?.no_site ?? "—", accent: "text-amber-300" },
            {
              label: "Avg Fit Score",
              value: stats ? `${stats.avg_fit_score}/10` : "—",
              accent: "text-white",
            },
          ].map((card) => (
            <div
              key={card.label}
              className="rounded-lg border border-zinc-800 bg-zinc-900/50 px-4 py-3"
            >
              <p className="text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                {card.label}
              </p>
              <p className={`mt-1 text-2xl font-semibold tabular-nums ${card.accent ?? "text-white"}`}>
                {card.value}
              </p>
            </div>
          ))}
        </section>

        {/* Filter Bar */}
        <section className="flex flex-wrap items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/30 p-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
            <input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search business, domain, email, address..."
              className="w-full rounded-md border border-zinc-800 bg-zinc-950 py-1.5 pl-8 pr-3 text-xs text-white placeholder:text-zinc-600 focus:border-white focus:outline-none"
            />
          </div>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="">All Statuses</option>
            {ALL_STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_META[s].label} ({stats?.by_status?.[s] ?? 0})
              </option>
            ))}
          </select>

          <select
            value={websiteFilter}
            onChange={(e) => setWebsiteFilter(e.target.value)}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="">All Sites</option>
            {(Object.keys(WEBSITE_TYPE_LABELS) as WebsiteType[]).map((wt) => (
              <option key={wt} value={wt}>
                {WEBSITE_TYPE_LABELS[wt]}
              </option>
            ))}
          </select>

          <select
            value={scaleFilter}
            onChange={(e) => setScaleFilter(e.target.value)}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="">All Scales</option>
            {(Object.keys(SCALE_LABELS) as ScaleTier[]).map((st) => (
              <option key={st} value={st}>
                {SCALE_LABELS[st]}
              </option>
            ))}
          </select>

          <select
            value={hasEmailFilter}
            onChange={(e) => setHasEmailFilter(e.target.value as "all" | "true" | "false")}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="all">Email: Any</option>
            <option value="true">Has Email</option>
            <option value="false">No Email</option>
          </select>

          <select
            value={minFit}
            onChange={(e) => setMinFit(e.target.value)}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="">Fit: Any</option>
            <option value="6">Fit 6+</option>
            <option value="7">Fit 7+</option>
            <option value="8">Fit 8+</option>
            <option value="9">Fit 9+</option>
          </select>

          <select
            value={`${sortBy}:${sortDir}`}
            onChange={(e) => {
              const [col, dir] = e.target.value.split(":");
              setSortBy(col);
              setSortDir(dir as "asc" | "desc");
            }}
            className="rounded-md border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 focus:border-white focus:outline-none"
          >
            <option value="fit_score:desc">Sort: Fit (High)</option>
            <option value="review_count:desc">Sort: Reviews (High)</option>
            <option value="rating:desc">Sort: Rating (High)</option>
            <option value="updated_at:desc">Sort: Updated</option>
            <option value="business_name:asc">Sort: Name (A-Z)</option>
          </select>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="px-2 py-1 text-xs text-zinc-400 underline underline-offset-2 hover:text-white"
            >
              Reset
            </button>
          )}

          {view === "kanban" && (
            <label className="ml-auto inline-flex cursor-pointer items-center gap-1.5 text-xs text-zinc-400">
              <input
                type="checkbox"
                checked={showClosed}
                onChange={(e) => setShowClosed(e.target.checked)}
                className="accent-white"
              />
              Show closed
            </label>
          )}
        </section>

        {/* Count & Bulk Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-400">
          <span>
            Showing <strong className="text-zinc-200">{leads.length}</strong> of{" "}
            <strong className="text-zinc-200">{total}</strong> leads
          </span>

          {view === "list" && selectedIds.size > 0 && (
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-zinc-300">{selectedIds.size} selected:</span>
              <button
                type="button"
                onClick={() => void handleBulkStatus("approved")}
                className="rounded border border-emerald-800 bg-emerald-950/60 px-2.5 py-1 text-emerald-300 hover:bg-emerald-900/60"
              >
                Approve
              </button>
              <button
                type="button"
                onClick={() => void handleBulkStatus("verified")}
                className="rounded border border-zinc-700 bg-zinc-900 px-2.5 py-1 text-zinc-200 hover:border-white"
              >
                Mark Verified
              </button>
              <button
                type="button"
                onClick={() => void handleBulkStatus("skipped")}
                className="rounded border border-zinc-800 bg-zinc-950 px-2.5 py-1 text-zinc-400 hover:text-white"
              >
                Skip
              </button>
              <button
                type="button"
                onClick={() => setSelectedIds(new Set())}
                className="px-1.5 py-1 text-zinc-500 hover:text-white"
              >
                Clear
              </button>
            </div>
          )}
        </div>

        {/* LIST VIEW */}
        {view === "list" ? (
          <div className="overflow-x-auto rounded-lg border border-zinc-800 bg-zinc-950">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-zinc-800 bg-zinc-900/60 text-[11px] uppercase tracking-wider text-zinc-400">
                  <th className="w-10 px-3 py-3">
                    <input
                      type="checkbox"
                      checked={leads.length > 0 && selectedIds.size === leads.length}
                      onChange={toggleSelectAll}
                      className="accent-white"
                      aria-label="Select all leads"
                    />
                  </th>
                  <th className="px-3 py-3 font-medium">Business</th>
                  <th className="px-3 py-3 font-medium">Email / Phone</th>
                  <th className="px-3 py-3 font-medium">Site & App</th>
                  <th className="px-3 py-3 font-medium">Scale</th>
                  <th className="px-3 py-3 text-right font-medium">Fit</th>
                  <th className="px-3 py-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80">
                {leads.length === 0 && !loading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-12 text-center text-sm text-zinc-500">
                      No leads match your current filters.
                    </td>
                  </tr>
                ) : (
                  leads.map((lead) => {
                    const hasApp = lead.has_ios_app || lead.has_android_app;
                    return (
                      <tr
                        key={lead.id}
                        onClick={() => setActiveLead(lead)}
                        className="cursor-pointer transition hover:bg-zinc-900/60"
                      >
                        <td
                          className="px-3 py-3"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleSelect(lead.id);
                          }}
                        >
                          <input
                            type="checkbox"
                            checked={selectedIds.has(lead.id)}
                            onChange={() => {}}
                            className="accent-white"
                            aria-label={`Select ${lead.business_name}`}
                          />
                        </td>
                        <td className="px-3 py-3">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-white">{lead.business_name}</span>
                            {lead.is_demo && (
                              <span className="rounded border border-zinc-800 px-1 py-0.2 text-[9px] uppercase text-zinc-500">
                                demo
                              </span>
                            )}
                          </div>
                          <div className="mt-0.5 text-xs text-zinc-500">
                            {lead.primary_type ? lead.primary_type.replaceAll("_", " ") : "—"}
                            {lead.address ? ` · ${lead.address.split(",").slice(0, 2).join(",")}` : ""}
                          </div>
                        </td>
                        <td className="px-3 py-3 text-xs">
                          {lead.contact_email ? (
                            <div className="flex items-center gap-1.5 text-zinc-200">
                              <span
                                className={`h-1.5 w-1.5 rounded-full ${
                                  lead.mx_valid ? "bg-emerald-400" : "bg-amber-400"
                                }`}
                                title={lead.mx_valid ? "MX valid" : "MX unverified"}
                              />
                              <span className="font-mono text-[11px]">{lead.contact_email}</span>
                            </div>
                          ) : (
                            <span className="text-zinc-600">No email</span>
                          )}
                          <div className="mt-0.5 text-zinc-400">{lead.phone || "—"}</div>
                        </td>
                        <td className="px-3 py-3 text-xs">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded border border-zinc-800 bg-zinc-900 px-2 py-0.5 text-[11px] text-zinc-300">
                              {WEBSITE_TYPE_LABELS[lead.website_type]}
                            </span>
                            {hasApp && (
                              <span className="rounded border border-zinc-700 bg-zinc-800 px-1.5 py-0.5 text-[10px] font-medium text-white">
                                {[lead.has_ios_app && "iOS", lead.has_android_app && "Android"]
                                  .filter(Boolean)
                                  .join("+")}
                              </span>
                            )}
                          </div>
                          {lead.tech_signals.length > 0 && (
                            <div className="mt-1 truncate font-mono text-[10px] text-zinc-500">
                              {lead.tech_signals.slice(0, 3).join(", ")}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-3 text-xs">
                          <div className="text-zinc-200">{SCALE_LABELS[lead.scale_tier]}</div>
                          <div className="mt-0.5 inline-flex items-center gap-1 text-zinc-500">
                            {lead.rating !== null && (
                              <>
                                <Star className="h-2.5 w-2.5 fill-zinc-500 text-zinc-500" />
                                {lead.rating.toFixed(1)} ·
                              </>
                            )}
                            {lead.review_count} rev
                          </div>
                        </td>
                        <td className="px-3 py-3 text-right font-mono text-sm font-semibold tabular-nums text-white">
                          {lead.fit_score}
                        </td>
                        <td className="px-3 py-3" onClick={(e) => e.stopPropagation()}>
                          <select
                            value={lead.status}
                            onChange={(e) =>
                              void handleQuickStatus(lead, e.target.value as LeadStatus)
                            }
                            className={`rounded-md border px-2 py-1 text-[11px] font-medium focus:outline-none ${
                              STATUS_META[lead.status].badge
                            }`}
                          >
                            {ALL_STATUSES.map((s) => (
                              <option key={s} value={s} className="bg-zinc-950 text-zinc-100">
                                {STATUS_META[s].label}
                              </option>
                            ))}
                          </select>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        ) : (
          /* KANBAN VIEW */
          <div className="flex gap-3 overflow-x-auto pb-4">
            {visibleColumns.map((colStatus) => {
              const colLeads = groupedByStatus.get(colStatus) ?? [];
              const meta = STATUS_META[colStatus];
              const isOver = dragOverStatus === colStatus;
              return (
                <div
                  key={colStatus}
                  onDragOver={(e) => {
                    e.preventDefault();
                    if (dragOverStatus !== colStatus) setDragOverStatus(colStatus);
                  }}
                  onDragLeave={() => {
                    if (dragOverStatus === colStatus) setDragOverStatus(null);
                  }}
                  onDrop={(e) => {
                    e.preventDefault();
                    setDragOverStatus(null);
                    if (draggedId === null) return;
                    const lead = leads.find((l) => l.id === draggedId);
                    setDraggedId(null);
                    if (lead) void handleQuickStatus(lead, colStatus);
                  }}
                  className={`flex w-72 shrink-0 flex-col rounded-lg border bg-zinc-900/30 transition ${
                    isOver ? "border-white ring-1 ring-white/40" : "border-zinc-800"
                  }`}
                >
                  <div className="flex items-center justify-between border-b border-zinc-800 px-3 py-2.5">
                    <div className="flex items-center gap-2">
                      <span className={`h-2 w-2 rounded-full ${meta.dot}`} />
                      <span className="text-xs font-semibold text-zinc-200">{meta.label}</span>
                    </div>
                    <span className="rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-[11px] text-zinc-400">
                      {colLeads.length}
                    </span>
                  </div>

                  <div className="min-h-[260px] flex-1 space-y-2 p-2.5">
                    {colLeads.map((lead) => (
                      <div
                        key={lead.id}
                        draggable
                        onDragStart={() => setDraggedId(lead.id)}
                        onDragEnd={() => {
                          setDraggedId(null);
                          setDragOverStatus(null);
                        }}
                        onClick={() => setActiveLead(lead)}
                        className={`cursor-grab rounded-md border border-zinc-800 bg-zinc-950 p-3 transition hover:border-zinc-500 active:cursor-grabbing ${
                          draggedId === lead.id ? "opacity-40" : ""
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <h3 className="text-xs font-semibold leading-snug text-white">
                            {lead.business_name}
                          </h3>
                          <span className="shrink-0 rounded bg-zinc-900 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-zinc-200">
                            {lead.fit_score}
                          </span>
                        </div>

                        <p className="mt-1 truncate font-mono text-[10px] text-zinc-400">
                          {lead.contact_email || "No email"}
                        </p>

                        <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px] text-zinc-400">
                          <span className="rounded border border-zinc-800 px-1.5 py-0.5">
                            {WEBSITE_TYPE_LABELS[lead.website_type]}
                          </span>
                          <span className="rounded border border-zinc-800 px-1.5 py-0.5">
                            {SCALE_LABELS[lead.scale_tier]}
                          </span>
                          {(lead.has_ios_app || lead.has_android_app) && (
                            <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-200">
                              App
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </main>

      {/* Detail Drawer */}
      {activeLead && (
        <LeadDrawer
          key={activeLead.id}
          lead={activeLead}
          onClose={() => setActiveLead(null)}
          onUpdated={(updated) => {
            setActiveLead(updated);
            void loadData();
          }}
          onDeleted={() => {
            setActiveLead(null);
            void loadData();
          }}
          onSuppressed={() => {
            setActiveLead(null);
            void loadData();
          }}
          onNotify={notify}
        />
      )}

      {/* Add Lead Modal */}
      {showAddModal && (
        <AddLeadModal
          onClose={() => setShowAddModal(false)}
          onCreated={() => {
            setShowAddModal(false);
            void loadData();
          }}
          onNotify={notify}
        />
      )}

      {/* Toast */}
      {toast && (
        <div className="fixed bottom-5 right-5 z-50 rounded-md border border-zinc-700 bg-zinc-900 px-4 py-2.5 text-xs font-medium text-white shadow-xl">
          {toast}
        </div>
      )}
    </div>
  );
}
