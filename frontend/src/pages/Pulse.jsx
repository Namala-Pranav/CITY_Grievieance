import { useEffect, useState } from "react";

import { api } from "../lib/api.js";
import { categoryLabel } from "../lib/format.js";

const CITIES = ["Hyderabad", "Bengaluru", "Delhi"];

function Stat({ label, value, tone = "text-asphalt" }) {
  return (
    <div className="bg-paint p-5">
      <p className="eyebrow">{label}</p>
      <p className={`mt-2 font-data text-3xl font-bold tabular-nums ${tone}`}>{value}</p>
    </div>
  );
}

export default function Pulse() {
  const [city, setCity] = useState("Hyderabad");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setData(null);
    setError(null);
    api.pulse(city).then(setData).catch((err) => setError(err.message));
  }, [city]);

  const categories = Object.entries(data?.by_category ?? {}).sort((a, b) => b[1] - a[1]);
  const maxCount = categories[0]?.[1] ?? 1;

  return (
    <div className="mx-auto max-w-5xl px-4 py-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">City Pulse</p>
          <h1 className="mt-2 font-display text-4xl font-extrabold">{city}</h1>
        </div>

        <div className="flex gap-1">
          {CITIES.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => setCity(option)}
              className={`px-3 py-2 font-data text-[11px] uppercase tracking-signage transition ${
                option === city
                  ? "bg-asphalt text-paint"
                  : "border border-asphalt/20 text-slate hover:text-asphalt"
              }`}
            >
              {option}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p role="alert" className="mt-8 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
          {error}
        </p>
      )}

      {!data && !error && <p className="mt-8 font-data text-sm text-slate">Loading…</p>}

      {data && (
        <>
          {/* The headline number gets the hazard bar treatment used everywhere
              else for priority, so the visual grammar stays consistent. */}
          <section className="mt-8 border border-asphalt/12 bg-chalk p-6">
            <div className="flex items-baseline justify-between gap-4">
              <p className="eyebrow">Civic pulse score</p>
              <p className="font-data text-5xl font-bold tabular-nums">
                {data.pulse_score}
                <span className="text-lg text-slate">/100</span>
              </p>
            </div>
            <div className="relative mt-3 h-3 overflow-hidden border border-asphalt/15">
              <div className="hazard absolute inset-0" aria-hidden="true" />
              <div
                className="relative h-full bg-verdigris"
                style={{ width: `${data.pulse_score}%` }}
              />
            </div>
            <p className="mt-3 text-xs leading-relaxed text-slate">
              Rises as issues get resolved, falls as high-priority issues pile up. Computed from
              the {data.total_issues} issues on this platform for {city} — not a measure of the
              city as a whole.
            </p>
          </section>

          <section className="mt-6 grid gap-px bg-asphalt/12 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Open issues" value={data.open_issues} />
            <Stat label="High priority" value={data.high_priority} tone="text-signal" />
            <Stat label="Work started" value={data.in_progress} />
            <Stat label="Resolved" value={data.resolved} tone="text-verdigris" />
          </section>

          <section className="mt-6 grid gap-px bg-asphalt/12 sm:grid-cols-3">
            <Stat label="Citizen signals" value={data.citizens_engaged} />
            <Stat label="Duplicate complaints avoided" value={data.duplicates_merged} />
            <Stat
              label="Most affected ward"
              value={data.most_affected_ward ?? "—"}
            />
          </section>

          {categories.length > 0 && (
            <section className="mt-10">
              <h2 className="eyebrow">Issues by category</h2>
              <ul className="mt-4 space-y-2">
                {categories.map(([key, count]) => (
                  <li key={key} className="flex items-center gap-4">
                    <span className="w-32 shrink-0 text-sm">{categoryLabel(key)}</span>
                    <span className="h-5 flex-1 bg-asphalt/5">
                      <span
                        className="block h-full bg-chevron"
                        style={{ width: `${(count / maxCount) * 100}%` }}
                      />
                    </span>
                    <span className="w-8 shrink-0 text-right font-data text-sm tabular-nums">
                      {count}
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {data.demo_issue_count > 0 && (
            <p className="mt-10 border border-asphalt/20 px-4 py-3 font-data text-[11px] uppercase tracking-signage text-slate">
              {data.demo_issue_count} of these {data.total_issues} issues are seeded demo data
            </p>
          )}
        </>
      )}
    </div>
  );
}
