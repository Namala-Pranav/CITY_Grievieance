import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import IssueCard from "../components/IssueCard.jsx";
import { api } from "../lib/api.js";

// The four things that happen between the shutter and a routed issue. This is a
// real sequence, so it is numbered; the numbers carry order, not decoration.
const PIPELINE = [
  { step: "Understand", detail: "The photo becomes a category, a description and a severity." },
  { step: "Locate", detail: "Your coordinates become a city and a ward." },
  { step: "Route", detail: "The city and category become a named department and its channel." },
  { step: "Consolidate", detail: "Nearby reports of the same problem become one issue." },
];

export default function Home() {
  const [issues, setIssues] = useState([]);
  const [loadError, setLoadError] = useState(null);

  useEffect(() => {
    api
      .listIssues({ city: "Hyderabad", limit: 6 })
      .then(setIssues)
      .catch((err) => setLoadError(err.message));
  }, []);

  return (
    <div>
      {/* ------------------------------------------------------------ hero */}
      <section className="border-b border-asphalt/12 bg-asphalt text-paint">
        <div className="mx-auto max-w-5xl px-4 py-16 sm:py-24">
          <p className="eyebrow text-chevron">Civic intelligence layer · Hyderabad pilot</p>

          <h1 className="mt-4 max-w-3xl font-display text-4xl font-extrabold leading-[1.05] sm:text-6xl">
            Tell us the problem.
            <br />
            <span className="text-chevron">We will find the right civic path.</span>
          </h1>

          <p className="mt-6 max-w-xl text-paint/70">
            You should not need to know which department owns a pothole. Photograph it. We work
            out what it is, who is responsible, and whether your neighbours already reported it.
          </p>

          <div className="mt-10 flex flex-wrap gap-3">
            <Link to="/report" className="btn-primary">
              Report with a photo
            </Link>
            <Link to="/map" className="btn border border-paint/30 text-paint hover:bg-paint/10">
              See issues nearby
            </Link>
          </div>
        </div>
      </section>

      {/* -------------------------------------------------------- pipeline */}
      <section className="mx-auto max-w-5xl px-4 py-14">
        <h2 className="eyebrow">What happens after the shutter</h2>
        <ol className="mt-6 grid gap-px bg-asphalt/12 sm:grid-cols-2 lg:grid-cols-4">
          {PIPELINE.map((item, index) => (
            <li key={item.step} className="bg-paint p-5">
              <span className="font-data text-[11px] tabular-nums text-slate">
                {String(index + 1).padStart(2, "0")}
              </span>
              <h3 className="mt-2 font-display text-base font-bold uppercase tracking-signage">
                {item.step}
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-slate">{item.detail}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* ----------------------------------------------------------- nearby */}
      <section className="mx-auto max-w-5xl px-4 pb-16">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="font-display text-2xl font-extrabold">Open in Hyderabad</h2>
          <Link
            to="/map"
            className="font-data text-[11px] uppercase tracking-signage text-slate underline"
          >
            View map
          </Link>
        </div>

        {loadError ? (
          <p className="mt-6 border-l-4 border-signal bg-signal/5 px-4 py-3 text-sm">
            Could not load issues: {loadError}
          </p>
        ) : issues.length === 0 ? (
          <div className="mt-6 border border-dashed border-asphalt/25 px-6 py-12 text-center">
            <p className="font-display text-lg font-bold">No issues reported yet</p>
            <p className="mx-auto mt-2 max-w-sm text-sm text-slate">
              Be the first. One photo of a pothole, a garbage pile or a dead streetlight starts
              the record for your area.
            </p>
            <Link to="/report" className="btn-primary mt-6">
              Report with a photo
            </Link>
          </div>
        ) : (
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {issues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
