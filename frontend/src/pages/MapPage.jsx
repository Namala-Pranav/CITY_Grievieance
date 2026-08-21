import { useEffect, useMemo, useState } from "react";

import IssueCard from "../components/IssueCard.jsx";
import IssueMap from "../components/IssueMap.jsx";
import { api } from "../lib/api.js";
import { CATEGORY_LABELS } from "../lib/format.js";

export default function MapPage() {
  const [issues, setIssues] = useState([]);
  const [category, setCategory] = useState("");
  const [error, setError] = useState(null);

  useEffect(() => {
    api
      .listIssues({ city: "Hyderabad", category, limit: 200 })
      .then(setIssues)
      .catch((err) => setError(err.message));
  }, [category]);

  const center = useMemo(() => {
    if (issues.length === 0) return [17.4065, 78.4772];
    const lat = issues.reduce((sum, i) => sum + i.latitude, 0) / issues.length;
    const lon = issues.reduce((sum, i) => sum + i.longitude, 0) / issues.length;
    return [lat, lon];
  }, [issues]);

  return (
    <div className="mx-auto max-w-5xl px-4 py-8">
      <p className="eyebrow">Public issue map · Hyderabad</p>
      <h1 className="mt-2 font-display text-3xl font-extrabold">
        {issues.length} {issues.length === 1 ? "issue" : "issues"}
      </h1>
      <p className="mt-1 text-sm text-slate">
        Each marker shows the issue&rsquo;s civic priority score.
      </p>

      <div className="mt-5 flex flex-wrap gap-1">
        <button
          type="button"
          onClick={() => setCategory("")}
          className={`px-3 py-1.5 font-data text-[11px] uppercase tracking-signage transition ${
            category === "" ? "bg-asphalt text-paint" : "border border-asphalt/20 text-slate"
          }`}
        >
          All
        </button>
        {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
          <button
            key={value}
            type="button"
            onClick={() => setCategory(value)}
            className={`px-3 py-1.5 font-data text-[11px] uppercase tracking-signage transition ${
              category === value
                ? "bg-asphalt text-paint"
                : "border border-asphalt/20 text-slate hover:text-asphalt"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {error && (
        <p role="alert" className="mt-6 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
          {error}
        </p>
      )}

      <div className="mt-6 border border-asphalt/12">
        <IssueMap issues={issues} center={center} className="h-[420px] w-full" />
      </div>

      {issues.length > 0 && (
        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {issues.map((issue) => (
            <IssueCard key={issue.id} issue={issue} />
          ))}
        </div>
      )}
    </div>
  );
}
