"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiRequest, ApiError } from "@/lib/api";
import { EmptyState, ErrorBanner, LoadingState, PageHeader, StatusBadge } from "@/components/ui";

interface MyReportSummary {
  id: string;
  category: string;
  title?: string;
  public_summary?: string;
  approx_area_name: string;
  status: string;
  created_at: string;
}

interface MatchLead {
  match_id: string;
  lost_report_id: string;
  found_summary: string;
  score_total: number;
  distance_km: number;
  status: string;
  strength_label?: string;
}

export default function MyReportsAndMatchesPage() {
  const [lostReports, setLostReports] = useState<MyReportSummary[]>([]);
  const [foundReports, setFoundReports] = useState<MyReportSummary[]>([]);
  const [matches, setMatches] = useState<MatchLead[]>([]);
  const [unauthenticated, setUnauthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiRequest<{ lost_reports: MyReportSummary[]; found_reports: MyReportSummary[] }>(
        "/api/v1/reports/mine",
      ),
      apiRequest<{ matches: MatchLead[] }>("/api/v1/matches/mine"),
    ])
      .then(([reportsRes, matchesRes]) => {
        setLostReports(reportsRes.lost_reports);
        setFoundReports(reportsRes.found_reports);
        setMatches(matchesRes.matches);
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          setUnauthenticated(true);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load your reports.");
        }
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState message="Loading your reports and match leads..." />;

  if (unauthenticated) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Strict Privacy"
          title="My reports and my matches"
          description="Public catalogues of lost and found items are disabled to protect privacy. Sign in to view your own reports and match leads."
        />
        <div className="card space-y-4">
          <p className="text-sm text-slate-700">
            Reports are visible only to their submitter, authorised jurisdiction police, and
            assigned reviewers.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/login" className="btn-primary">
              Sign In
            </Link>
            <Link href="/register" className="btn-secondary">
              Create Account
            </Link>
            <Link href="/report-found/guest" className="btn-secondary">
              Guest Found Report
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Strict Privacy"
        title="My reports and my matches"
        description="Your private lost and found reports and owner-only match leads."
      />

      {error ? <ErrorBanner message={error} /> : null}

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold text-slate-900">
            My Match Leads ({matches.length})
          </h2>
          <Link href="/matches" className="text-xs font-semibold text-teal-700 hover:underline">
            Open full Matches view
          </Link>
        </div>
        {matches.length === 0 ? (
          <EmptyState
            title="No match leads yet"
            description="When a found report matches your lost report on category, description, location, and time, a lead appears here."
            action={
              <Link href="/report-lost" className="btn-primary">
                Report Lost Item
              </Link>
            }
          />
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {matches.map((m) => (
              <article key={m.match_id} className="card space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-bold text-emerald-800">
                    {m.strength_label || "Possible"} · {Math.round(m.score_total * 100)}%
                  </span>
                  <StatusBadge status={m.status} />
                </div>
                <p className="text-sm font-semibold text-slate-900">{m.found_summary}</p>
                <p className="text-xs text-slate-600">
                  Approx. distance: {m.distance_km.toFixed(2)} km
                </p>
                <Link href="/matches" className="btn-secondary inline-flex">
                  Review &amp; Claim
                </Link>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="grid gap-6 md:grid-cols-2">
        <div className="space-y-3">
          <h2 className="text-base font-bold text-slate-900">
            My Lost Reports ({lostReports.length})
          </h2>
          {lostReports.length === 0 ? (
            <p className="text-sm text-slate-500">No lost reports submitted yet.</p>
          ) : (
            lostReports.map((r) => (
              <article key={r.id} className="card space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase text-teal-700">{r.category}</span>
                  <StatusBadge status={r.status} />
                </div>
                <h3 className="text-sm font-bold text-slate-900">{r.title || r.category}</h3>
                <p className="text-xs text-slate-600">{r.approx_area_name}</p>
                <Link
                  href={`/reports/lost/${r.id}`}
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  View details &amp; PoliceLink
                </Link>
              </article>
            ))
          )}
        </div>

        <div className="space-y-3">
          <h2 className="text-base font-bold text-slate-900">
            My Found Reports ({foundReports.length})
          </h2>
          {foundReports.length === 0 ? (
            <p className="text-sm text-slate-500">No found reports submitted yet.</p>
          ) : (
            foundReports.map((r) => (
              <article key={r.id} className="card space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase text-teal-700">{r.category}</span>
                  <StatusBadge status={r.status} />
                </div>
                <h3 className="text-sm font-bold text-slate-900">
                  {r.public_summary || r.category}
                </h3>
                <p className="text-xs text-slate-600">{r.approx_area_name}</p>
                <Link
                  href={`/reports/found/${r.id}`}
                  className="text-xs font-semibold text-teal-700 hover:underline"
                >
                  View private report
                </Link>
              </article>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
