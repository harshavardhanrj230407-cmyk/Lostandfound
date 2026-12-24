"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { EmptyState, ErrorBanner, LoadingState, PageHeader, SuccessBanner } from "@/components/ui";

interface PoliceRoutingItem {
  id: string;
  lost_report_id: string;
  routing_ref: string;
  jurisdiction_name: string;
  station_code: string;
  transmission_mode: string;
  status: string;
  delivery_attempts: number;
  official_case_ref: string | null;
  officially_acknowledged: boolean;
  category?: string;
  report_title?: string;
  approx_area_name?: string;
  lost_at?: string;
}

interface RoutingEvent {
  id: string;
  from_status: string | null;
  to_status: string;
  actor_role: string;
  event_type: string;
  note: string;
  created_at: string;
}

interface RoutingDetail extends PoliceRoutingItem {
  report_summary: {
    category: string;
    title: string;
    description: string;
    approx_area_name: string;
    lost_at: string;
    report_status: string;
  };
  events: RoutingEvent[];
}

export default function PoliceDashboardPage() {
  const [routings, setRoutings] = useState<PoliceRoutingItem[]>([]);
  const [selected, setSelected] = useState<RoutingDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [nextStatus, setNextStatus] = useState("acknowledged");
  const [note, setNote] = useState("");
  const [officialRef, setOfficialRef] = useState("");
  const [saving, setSaving] = useState(false);

  async function loadList(filter = statusFilter) {
    setLoading(true);
    setError(null);
    try {
      const qs = filter ? `?status=${encodeURIComponent(filter)}` : "";
      const res = await apiRequest<{ routings: PoliceRoutingItem[] }>(`/api/v1/police/routings${qs}`);
      setRoutings(res.routings);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Sign in with an MFA-verified police or admin account to view PoliceLink.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    apiRequest<{ routings: PoliceRoutingItem[] }>("/api/v1/police/routings")
      .then((res) => {
        if (active) setRoutings(res.routings);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiError
              ? err.message
              : "Sign in with an MFA-verified police or admin account to view PoliceLink.",
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function openDetail(id: string) {
    setError(null);
    setSuccess(null);
    try {
      const d = await apiRequest<RoutingDetail>(`/api/v1/police/routings/${id}`);
      setSelected(d);
      setOfficialRef(d.official_case_ref ?? "");
      setNote("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load routing details.");
    }
  }

  async function submitUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setError(null);
    setSuccess(null);
    if (note.trim().length < 3) {
      setError("Please enter a short review note (at least 3 characters).");
      return;
    }
    setSaving(true);
    try {
      await apiRequest(`/api/v1/police/routings/${selected.id}/status`, {
        method: "POST",
        body: JSON.stringify({
          status: nextStatus,
          note: note.trim(),
          official_case_ref: officialRef.trim() || undefined,
        }),
      });
      setSuccess(`Updated ${selected.routing_ref} to ${nextStatus.replace(/_/g, " ")}.`);
      await openDetail(selected.id);
      await loadList();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update routing status.");
    } finally {
      setSaving(false);
    }
  }

  async function retryDelivery(id: string) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/api/v1/police/routings/${id}/retry`, { method: "POST" });
      setSuccess("Retry recorded.");
      await openDetail(id);
      await loadList();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not retry delivery.");
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="PoliceLink"
        title="Police Routing Dashboard"
        description="Jurisdiction-scoped review queue for Lost Reports. MFA is required for all police and admin access."
      />

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
        <strong>Manual fallback mode:</strong> No official external police API is integrated in this
        deployment. Reports remain marked as <code>pending_manual_submission</code> until an
        authorised officer explicitly acknowledges them.
      </div>

      {error ? <ErrorBanner message={error} /> : null}
      {success ? <SuccessBanner message={success} /> : null}

      <div className="flex flex-wrap items-center gap-3">
        <label htmlFor="police-status-filter" className="text-xs font-semibold text-slate-700">
          Filter status:
        </label>
        <select
          id="police-status-filter"
          className="input w-auto"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            loadList(e.target.value);
          }}
        >
          <option value="">All statuses</option>
          <option value="pending_manual_submission">Pending manual submission</option>
          <option value="queued">Queued</option>
          <option value="delivery_failed">Delivery failed</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="under_review">Under review</option>
          <option value="info_required">Info required</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      {loading ? (
        <LoadingState message="Loading PoliceLink routing queue..." />
      ) : routings.length === 0 ? (
        <EmptyState
          title="No routed reports found"
          description="Submitted Lost Reports automatically appear here for the assigned jurisdiction."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-3">
            {routings.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => openDetail(r.id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selected?.id === r.id
                    ? "border-emerald-600 bg-emerald-50"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-slate-900">
                    {r.routing_ref}
                  </span>
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                    {r.status.replace(/_/g, " ")}
                  </span>
                </div>
                <p className="mt-1 text-sm font-semibold text-slate-900">
                  {r.report_title || r.category || "Lost Report"}
                </p>
                <p className="mt-0.5 text-xs text-slate-600">
                  {r.jurisdiction_name} · {r.approx_area_name || "Bengaluru"}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">
                  {r.officially_acknowledged
                    ? `Acknowledged${r.official_case_ref ? ` · Ref: ${r.official_case_ref}` : ""}`
                    : "Not officially acknowledged yet"}
                </p>
              </button>
            ))}
          </div>

          <div>
            {selected ? (
              <div className="card space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-bold text-slate-900">{selected.routing_ref}</h2>
                    <p className="text-xs text-slate-600">{selected.jurisdiction_name}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => retryDelivery(selected.id)}
                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    Record retry
                  </button>
                </div>

                <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
                  <p className="font-semibold text-slate-900">{selected.report_summary.title}</p>
                  <p className="mt-1">{selected.report_summary.description}</p>
                  <p className="mt-1 text-slate-500">
                    Category: {selected.report_summary.category} · Area:{" "}
                    {selected.report_summary.approx_area_name}
                  </p>
                </div>

                <form onSubmit={submitUpdate} className="space-y-3 border-t border-slate-100 pt-3">
                  <div>
                    <label htmlFor="pl-next-status" className="label">
                      Update status
                    </label>
                    <select
                      id="pl-next-status"
                      className="input"
                      value={nextStatus}
                      onChange={(e) => setNextStatus(e.target.value)}
                    >
                      <option value="acknowledged">Acknowledged</option>
                      <option value="under_review">Under review</option>
                      <option value="info_required">Additional info required</option>
                      <option value="closed">Closed</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="pl-official-ref" className="label">
                      Official case / NCR reference (optional)
                    </label>
                    <input
                      id="pl-official-ref"
                      className="input"
                      value={officialRef}
                      onChange={(e) => setOfficialRef(e.target.value)}
                      placeholder="Only enter when issued by the authority"
                    />
                  </div>
                  <div>
                    <label htmlFor="pl-note" className="label">
                      Review note
                    </label>
                    <textarea
                      id="pl-note"
                      className="input"
                      rows={2}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="Action taken or information requested"
                    />
                  </div>
                  <button type="submit" disabled={saving} className="btn-primary w-full">
                    {saving ? "Saving..." : "Update routing record"}
                  </button>
                </form>

                <div className="border-t border-slate-100 pt-3">
                  <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
                    Audit Timeline
                  </h3>
                  <ul className="mt-2 space-y-2 text-xs text-slate-700">
                    {selected.events.map((ev) => (
                      <li key={ev.id} className="rounded-lg bg-slate-50 p-2">
                        <span className="font-semibold">{ev.to_status.replace(/_/g, " ")}</span>{" "}
                        <span className="text-slate-500">({ev.actor_role})</span>
                        {ev.note ? <p className="mt-0.5 text-slate-600">{ev.note}</p> : null}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            ) : (
              <div className="card text-sm text-slate-500">
                Select a routing record to view details, timeline, and status actions.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
