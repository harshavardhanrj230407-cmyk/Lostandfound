"use client";

import { useEffect, useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { EmptyState, ErrorBanner, LoadingState, PageHeader } from "@/components/ui";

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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([
      apiRequest<{ centres: CustodyCentre[] }>("/api/v1/custody/centres?city=Bengaluru"),
      apiRequest<{ deposits: DepositRecord[] }>("/api/v1/custody/mine").catch(() => ({
        deposits: [],
      })),
    ])
      .then(([c, d]) => {
        if (active) {
          setCentres(c.centres);
          setDeposits(d.deposits);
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

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="SafeCustody"
        title="Authorised Drop-off Centres & Custody Tracking"
        description="Hand found items over safely at a staffed police desk or verified venue counter. Items remain marked as declared until authorised personnel confirm receipt."
      />

      {error ? <ErrorBanner message={error} /> : null}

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
