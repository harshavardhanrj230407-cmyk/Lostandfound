"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Clock } from "lucide-react";
import { apiRequest, ApiError, formatDate } from "@/lib/api";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from "@/components/ui";

interface HistoryEntry {
  id: string;
  from_status: string | null;
  from_status_label: string | null;
  to_status: string;
  to_status_label: string;
  actor_role: string;
  reason: string;
  created_at: string;
}

interface HistoryResponse {
  report_type: string;
  report_id: string;
  current_status: string;
  current_status_label: string;
  history: HistoryEntry[];
}

export default function ReportHistoryPage() {
  const params = useParams<{ type: string; id: string }>();
  const reportType = params?.type || "lost";
  const reportId = params?.id || "";
  const [data, setData] = useState<HistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [maskDoc, setMaskDoc] = useState(false);
  const [uploading, setUploading] = useState(false);

  const [editDesc, setEditDesc] = useState("");
  const [editBrand, setEditBrand] = useState("");
  const [editColor, setEditColor] = useState("");
  const [savingEdit, setSavingEdit] = useState(false);

  useEffect(() => {
    if (!reportId) return;
    apiRequest<HistoryResponse>(`/api/v1/reports/${reportType}/${reportId}/history`)
      .then(setData)
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 401
            ? "Please sign in to view report status history."
            : err instanceof Error
              ? err.message
              : "Could not load status history.",
        ),
      )
      .finally(() => setLoading(false));
  }, [reportType, reportId]);

  async function onUploadPhoto(e: React.FormEvent) {
    e.preventDefault();
    setActionMsg(null);
    setActionErr(null);
    if (!photoFile) {
      setActionErr("Select a JPEG, PNG, or WebP photo first.");
      return;
    }
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", photoFile);
      form.append("mask_sensitive_document", maskDoc ? "true" : "false");
      await apiRequest(`/api/v1/reports/${reportType}/${reportId}/images`, {
        method: "POST",
        body: form,
      });
      setActionMsg("Photo uploaded, EXIF stripped, and attached privately.");
      setPhotoFile(null);
    } catch (err) {
      setActionErr(err instanceof ApiError ? err.message : "Could not upload photo.");
    } finally {
      setUploading(false);
    }
  }

  async function onSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    setActionMsg(null);
    setActionErr(null);
    if (editDesc.trim().length > 0 && editDesc.trim().length < 10) {
      setActionErr("Updated description must be at least 10 characters.");
      return;
    }
    const payload: Record<string, string> = {};
    if (editDesc.trim()) payload.description = editDesc.trim();
    if (editBrand.trim()) payload.brand = editBrand.trim();
    if (editColor.trim()) payload.color = editColor.trim();
    if (Object.keys(payload).length === 0) {
      setActionErr("Enter at least one field to update.");
      return;
    }
    setSavingEdit(true);
    try {
      await apiRequest(`/api/v1/reports/${reportType}/${reportId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setActionMsg("Report updated and matching re-checked.");
      setEditDesc("");
      setEditBrand("");
      setEditColor("");
    } catch (err) {
      setActionErr(err instanceof ApiError ? err.message : "Could not update report.");
    } finally {
      setSavingEdit(false);
    }
  }

  if (loading) return <LoadingState message="Loading status history..." />;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        eyebrow="Audit Trail"
        title="Report Status History"
        description={`Every transition recorded with date, actor role, and reason for this ${reportType} report.`}
        actions={
          <Link href="/dashboard" className="btn-secondary">
            Back to dashboard
          </Link>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}

      {data ? (
        <div className="card space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Report ID
              </p>
              <p className="font-mono text-xs text-slate-700">{data.report_id}</p>
            </div>
            <StatusBadge status={data.current_status} label={data.current_status_label} />
          </div>

          {data.history.length === 0 ? (
            <EmptyState
              title="No history entries yet"
              description="Status transitions will appear here as the report is reviewed and processed."
            />
          ) : (
            <ol className="relative space-y-5 border-l-2 border-emerald-200 pl-6">
              {data.history.map((entry) => (
                <li key={entry.id} className="relative">
                  <span
                    className="absolute -left-[31px] top-1 flex h-4 w-4 items-center justify-center rounded-full bg-emerald-700 text-white"
                    aria-hidden="true"
                  >
                    <Clock className="h-2.5 w-2.5" />
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={entry.to_status} label={entry.to_status_label} />
                    <span className="text-xs font-semibold uppercase text-slate-500">
                      by {entry.actor_role}
                    </span>
                    <span className="text-xs text-slate-500">{formatDate(entry.created_at)}</span>
                  </div>
                  <p className="mt-1.5 text-sm text-slate-800">{entry.reason || "Status updated."}</p>
                  {entry.from_status_label ? (
                    <p className="mt-0.5 text-xs text-slate-500">
                      Previous: {entry.from_status_label}
                    </p>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
        </div>
      ) : null}

      {data ? (
        <div className="grid gap-6 md:grid-cols-2">
          <form onSubmit={onUploadPhoto} className="card space-y-3">
            <h2 className="text-base font-bold text-slate-900">Upload Item Photo</h2>
            <p className="text-xs text-slate-600">
              EXIF/GPS metadata is stripped automatically. Files are stored privately.
            </p>
            {actionErr ? <ErrorBanner message={actionErr} /> : null}
            {actionMsg ? <SuccessBanner message={actionMsg} /> : null}
            <div>
              <label htmlFor="report-photo-input" className="label">
                Image (JPEG, PNG, WebP)
              </label>
              <input
                id="report-photo-input"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="input"
                onChange={(e) => setPhotoFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={maskDoc}
                onChange={(e) => setMaskDoc(e.target.checked)}
              />
              <span>Mask sensitive ID / card document regions</span>
            </label>
            <button type="submit" disabled={uploading} className="btn-primary w-full">
              {uploading ? "Uploading..." : "Upload photo"}
            </button>
          </form>

          <form onSubmit={onSaveEdit} className="card space-y-3">
            <h2 className="text-base font-bold text-slate-900">Edit Report Details</h2>
            <p className="text-xs text-slate-600">
              Only the report owner can edit active details. Matching re-runs automatically.
            </p>
            <div>
              <label htmlFor="edit-report-desc" className="label">
                Updated description
              </label>
              <textarea
                id="edit-report-desc"
                rows={2}
                className="input"
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
                placeholder="Add clearer details (optional)"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="edit-report-brand" className="label">
                  Brand
                </label>
                <input
                  id="edit-report-brand"
                  className="input"
                  value={editBrand}
                  onChange={(e) => setEditBrand(e.target.value)}
                />
              </div>
              <div>
                <label htmlFor="edit-report-color" className="label">
                  Color
                </label>
                <input
                  id="edit-report-color"
                  className="input"
                  value={editColor}
                  onChange={(e) => setEditColor(e.target.value)}
                />
              </div>
            </div>
            <button type="submit" disabled={savingEdit} className="btn-secondary w-full">
              {savingEdit ? "Saving..." : "Save changes"}
            </button>
          </form>
        </div>
      ) : null}
    </div>
  );
}
