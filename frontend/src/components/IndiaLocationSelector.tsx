"use client";

import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";

interface StateOption {
  state_code: string;
  name: string;
  kind: string;
}

interface DistrictOption {
  district_code: string;
  name: string;
}

interface CategoryOption {
  id: string;
  label: string;
}

export interface IndiaLocationValue {
  state: string;
  district: string;
  cityTown: string;
  locality: string;
  landmark: string;
  locationCategory: string;
}

export function IndiaLocationSelector({
  value,
  onChange,
}: {
  value: IndiaLocationValue;
  onChange: (next: IndiaLocationValue) => void;
}) {
  const [states, setStates] = useState<StateOption[]>([]);
  const [districts, setDistricts] = useState<DistrictOption[]>([]);
  const [locCategories, setLocCategories] = useState<CategoryOption[]>([]);

  useEffect(() => {
    apiRequest<{ states: StateOption[] }>("/api/v1/locations/states")
      .then((res) => setStates(res.states))
      .catch(() => setStates([]));
    apiRequest<{ categories: CategoryOption[] }>("/api/v1/locations/categories")
      .then((res) => setLocCategories(res.categories))
      .catch(() => setLocCategories([]));
  }, []);

  useEffect(() => {
    if (!value.state) return;
    apiRequest<{ districts: DistrictOption[] }>(
      `/api/v1/locations/districts?state=${encodeURIComponent(value.state)}`,
    )
      .then((res) => setDistricts(res.districts))
      .catch(() => setDistricts([]));
  }, [value.state]);

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div>
        <label htmlFor="ind-state" className="label">
          State / Union Territory
        </label>
        <select
          id="ind-state"
          className="input"
          value={value.state}
          onChange={(e) => onChange({ ...value, state: e.target.value, district: "" })}
        >
          {states.length === 0 ? (
            <option value={value.state}>{value.state}</option>
          ) : (
            states.map((s) => (
              <option key={s.state_code} value={s.name}>
                {s.name} ({s.kind})
              </option>
            ))
          )}
        </select>
      </div>
      <div>
        <label htmlFor="ind-district" className="label">
          District (or type manually)
        </label>
        <input
          id="ind-district"
          list="ind-district-list"
          className="input"
          value={value.district}
          onChange={(e) => onChange({ ...value, district: e.target.value })}
          placeholder="e.g. Bengaluru Urban"
        />
        <datalist id="ind-district-list">
          {districts.map((d) => (
            <option key={d.district_code} value={d.name} />
          ))}
        </datalist>
      </div>
      <div>
        <label htmlFor="ind-city" className="label">
          City / Town
        </label>
        <input
          id="ind-city"
          className="input"
          value={value.cityTown}
          onChange={(e) => onChange({ ...value, cityTown: e.target.value })}
          placeholder="e.g. Bengaluru"
        />
      </div>
      <div>
        <label htmlFor="ind-loc-cat" className="label">
          Location Type
        </label>
        <select
          id="ind-loc-cat"
          className="input"
          value={value.locationCategory}
          onChange={(e) => onChange({ ...value, locationCategory: e.target.value })}
        >
          {locCategories.length === 0 ? (
            <option value="other">Other</option>
          ) : (
            locCategories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))
          )}
        </select>
      </div>
      <div>
        <label htmlFor="ind-locality" className="label">
          Locality / Area
        </label>
        <input
          id="ind-locality"
          className="input"
          value={value.locality}
          onChange={(e) => onChange({ ...value, locality: e.target.value })}
          placeholder="e.g. Jayanagar 4th Block"
        />
      </div>
      <div>
        <label htmlFor="ind-landmark" className="label">
          Nearby Landmark (optional)
        </label>
        <input
          id="ind-landmark"
          className="input"
          value={value.landmark}
          onChange={(e) => onChange({ ...value, landmark: e.target.value })}
          placeholder="e.g. Near Metro Station"
        />
      </div>
    </div>
  );
}
