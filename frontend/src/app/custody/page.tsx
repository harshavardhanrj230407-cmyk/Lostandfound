"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError, UserSummary } from "@/lib/api";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  SuccessBanner,
} from "@/components/ui";

interface CustodyCentre {
  id: string;
  name: string;
  centre_type: string;
  locality: string;
  city: string;
  hours: string;
  tip: string;
}

interface DepositRecord {
  id: string;
  custody_ref: string;
  centre_name: string;
  locality: string;
  status: string;
  officially_confirmed: boolean;
  receipt_ref: string | null;
}

export default function CustodyPage() {
  const [centres, setCentres] = useState<CustodyCentre[]>([]);
  const [deposits, setDeposits] = useState<DepositRecord[]>([]);
  const [user, setUser] = useState<UserSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [foundReportId, setFoundReportId] = useState("");
  const [centreName, setCentreName] = useState("");
  const [centreType, setCentreType] = useState("police_station");
  const [venueId, setVenueId] = useState("");
  const [locality, setLocality] = useState("Jayanagar");
  const [receiptRef, setReceiptRef] = useState("");
  const [notes, setNotes] = useState("");
  const [declaring, setDeclaring] = useState(false);

  const [confirmCustodyId, setConfirmCustodyId] = useState("");
  const [confirmStatus, setConfirmStatus] = useState("acknowledged");
  const [confirmReceipt, setConfirmReceipt] = useState("");
  const [confirmNote, setConfirmNote] = useState("");
  const [confirming, setConfirming] = useState(false);

  async function refreshDeposits() {
    try {
      const d = await apiRequest<{ deposits: DepositRecord[] }>("/api/v1/custody/mine");
      setDeposits(d.deposits);
    } catch {
      // ignore if signed out
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<{ centres: CustodyCentre[] }>("/api/v1/custody/centres?city=Bengaluru"),
      apiRequest<{ deposits: DepositRecord[] }>("/api/v1/custody/mine").catch(() => ({
        deposits: [],
      })),
      apiRequest<UserSummary>("/api/v1/auth/me").catch(() => null),
    ])
      .then(([c, d, u]) => {
        if (active) {
          setCentres(c.centres);
          setDeposits(d.deposits);
          setUser(u);
          if (c.centres.length > 0) setCentreName(c.centres[0].name);
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Could not load custody centres.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function onDeclareDeposit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (!foundReportId.trim() || !centreName.trim()) {
      setError("Enter both Found Report ID and Centre Name.");
      return;
    }
    setDeclaring(true);
    try {
      const res = await apiRequest<{ custody_ref: string; status: string }>(
        "/api/v1/custody/deposits",
        {
          method: "POST",
          body: JSON.stringify({
            found_report_id: foundReportId.trim(),
            venue_id: venueId.trim() || undefined,
            centre_name: centreName.trim(),
            centre_type: centreType,
            locality: locality.trim(),
            receipt_ref: receiptRef.trim() || undefined,
            notes: notes.trim(),
          }),
        },
      );
      setSuccess(
        `Deposit declared (${res.custody_ref}, status: ${res.status}). Awaiting authorised staff confirmation.`,
      );
      setFoundReportId("");
      setReceiptRef("");
      setNotes("");
      await refreshDeposits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not declare deposit.");
    } finally {
      setDeclaring(false);
    }
  }

  async function onConfirmCustody(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (!confirmCustodyId.trim() || confirmNote.trim().length < 3) {
      setError("Enter Custody ID and a confirmation note (at least 3 characters).");
      return;
    }
    setConfirming(true);
    try {
      const res = await apiRequest<{ custody_ref: string; status: string; officially_confirmed: boolean }>(
        `/api/v1/custody/deposits/${encodeURIComponent(confirmCustodyId.trim())}/confirm`,
        {
          method: "POST",
          body: JSON.stringify({
            status: confirmStatus,
            note: confirmNote.trim(),
            receipt_ref: confirmReceipt.trim() || undefined,
          }),
        },
      );
      setSuccess(
        `Custody ${res.custody_ref} updated to ${res.status} (officially_confirmed: ${String(res.officially_confirmed)}).`,
      );
      setConfirmNote("");
      await refreshDeposits();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not confirm custody.");
    } finally {
      setConfirming(false);
    }
  }

  const isStaff = user && ["venue", "police", "admin"].includes(user.role);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="SafeCustody"
        title="Authorised Drop-off Centres & Custody Tracking"
        description="Hand found items over safely at a staffed police desk or verified venue counter. Items remain marked as declared until authorised personnel confirm receipt."
      />

      {error ? <ErrorBanner message={error} /> : null}
      {success ? <SuccessBanner message={success} /> : null}

      {loading ? (
        <LoadingState message="Loading authorised drop-off centres..." />
      ) : (
        <>
          <section className="space-y-3">
            <h2 className="text-lg font-bold text-slate-900">Bengaluru Drop-off Centres</h2>
            {centres.length === 0 ? (
              <EmptyState
                title="No centres listed"
                description="Authorised collection centres will appear here once configured."
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {centres.map((c) => (
                  <div key={c.id} className="card space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <h3 className="text-sm font-bold text-slate-900">{c.name}</h3>
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                        {c.centre_type.replace(/_/g, " ")}
                      </span>
                    </div>
                    <p className="text-xs text-slate-600">
                      {c.locality}, {c.city}
                      {c.hours ? ` · ${c.hours}` : ""}
                    </p>
                    <p className="text-xs text-slate-500">{c.tip}</p>
                  </div>
                ))}
              </div>
            )}
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <form onSubmit={onDeclareDeposit} className="card space-y-3">
              <h2 className="text-base font-bold text-slate-900">Declare Item Deposit (Finder)</h2>
              <div>
                <label htmlFor="custody-found-id" className="label">
                  Found Report ID
                </label>
                <input
                  id="custody-found-id"
                  className="input font-mono text-xs"
                  value={foundReportId}
                  onChange={(e) => setFoundReportId(e.target.value)}
                  placeholder="UUID of your found report"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="custody-centre-type" className="label">
                    Centre type
                  </label>
                  <select
                    id="custody-centre-type"
                    className="input"
                    value={centreType}
                    onChange={(e) => setCentreType(e.target.value)}
                  >
                    <option value="police_station">Police station</option>
                    <option value="verified_venue">Verified venue</option>
                    <option value="transit_station">Transit station</option>
                    <option value="mall">Mall desk</option>
                    <option value="collection_centre">Collection centre</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="custody-locality" className="label">
                    Locality
                  </label>
                  <input
                    id="custody-locality"
                    className="input"
                    value={locality}
                    onChange={(e) => setLocality(e.target.value)}
                  />
                </div>
              </div>
              <div>
                <label htmlFor="custody-centre-name" className="label">
                  Centre name
                </label>
                <input
                  id="custody-centre-name"
                  className="input"
                  value={centreName}
                  onChange={(e) => setCentreName(e.target.value)}
                />
              </div>
              {centreType === "verified_venue" ? (
                <div>
                  <label htmlFor="custody-venue-id" className="label">
                    Verified Venue ID
                  </label>
                  <input
                    id="custody-venue-id"
                    className="input font-mono text-xs"
                    value={venueId}
                    onChange={(e) => setVenueId(e.target.value)}
                    placeholder="Required for verified venues"
                  />
                </div>
              ) : null}
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label htmlFor="custody-receipt" className="label">
                    Receipt ref (optional)
                  </label>
                  <input
                    id="custody-receipt"
                    className="input"
                    value={receiptRef}
                    onChange={(e) => setReceiptRef(e.target.value)}
                  />
                </div>
                <div>
                  <label htmlFor="custody-notes" className="label">
                    Notes (optional)
                  </label>
                  <input
                    id="custody-notes"
                    className="input"
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>
              </div>
              <button type="submit" disabled={declaring} className="btn-primary w-full">
                {declaring ? "Declaring..." : "Declare deposit"}
              </button>
            </form>

            {isStaff ? (
              <form onSubmit={onConfirmCustody} className="card space-y-3">
                <h2 className="text-base font-bold text-slate-900">
                  Authorised Staff Confirmation
                </h2>
                <p className="text-xs text-slate-600">
                  Venue accounts can confirm only deposits bound to their own verified venue.
                </p>
                <div>
                  <label htmlFor="confirm-custody-id" className="label">
                    Custody Record ID
                  </label>
                  <input
                    id="confirm-custody-id"
                    className="input font-mono text-xs"
                    value={confirmCustodyId}
                    onChange={(e) => setConfirmCustodyId(e.target.value)}
                    placeholder="UUID of custody record"
                  />
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label htmlFor="confirm-status" className="label">
                      Decision
                    </label>
                    <select
                      id="confirm-status"
                      className="input"
                      value={confirmStatus}
                      onChange={(e) => setConfirmStatus(e.target.value)}
                    >
                      <option value="acknowledged">Acknowledge receipt</option>
                      <option value="handed_over">Mark handed over</option>
                      <option value="rejected">Reject declaration</option>
                    </select>
                  </div>
                  <div>
                    <label htmlFor="confirm-receipt" className="label">
                      Official receipt ref
                    </label>
                    <input
                      id="confirm-receipt"
                      className="input"
                      value={confirmReceipt}
                      onChange={(e) => setConfirmReceipt(e.target.value)}
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="confirm-note" className="label">
                    Staff note
                  </label>
                  <input
                    id="confirm-note"
                    className="input"
                    value={confirmNote}
                    onChange={(e) => setConfirmNote(e.target.value)}
                    placeholder="Signed physical receipt / shelf code"
                  />
                </div>
                <button type="submit" disabled={confirming} className="btn-secondary w-full">
                  {confirming ? "Updating..." : "Confirm custody action"}
                </button>
              </form>
            ) : null}
          </div>

          <section className="space-y-3">
            <h2 className="text-lg font-bold text-slate-900">Your Custody Declarations</h2>
            {deposits.length === 0 ? (
              <EmptyState
                title="No deposit declarations yet"
                description="Sign in after declaring a found item deposit to track its chain-of-custody status."
              />
            ) : (
              <div className="space-y-2">
                {deposits.map((d) => (
                  <div key={d.id} className="card flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-mono text-xs font-bold text-slate-900">{d.custody_ref}</p>
                      <p className="text-xs text-slate-600">
                        {d.centre_name} · {d.locality}
                      </p>
                    </div>
                    <div className="text-right">
                      <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                        {d.status.replace(/_/g, " ")}
                      </span>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {d.officially_confirmed
                          ? "Officially confirmed"
                          : "Awaiting staff confirmation"}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
