import { Link } from "react-router-dom";

import { categoryLabel, STATUS_LABELS, timeAgo } from "../lib/format.js";
import PriorityMeter from "./PriorityMeter.jsx";

export default function IssueCard({ issue }) {
  return (
    <Link
      to={`/issue/${issue.id}`}
      className="plate group block p-4 transition hover:border-asphalt/30"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="eyebrow">
            {categoryLabel(issue.category)}
            {issue.ward ? ` · ${issue.ward}` : ""}
          </p>
          <h3 className="mt-1 font-display text-base font-bold leading-snug group-hover:underline">
            {issue.title}
          </h3>
        </div>
        {issue.safety_risk && (
          <span className="shrink-0 bg-signal px-2 py-1 font-data text-[10px] uppercase tracking-signage text-chalk">
            Safety
          </span>
        )}
      </div>

      <div className="mt-3">
        <PriorityMeter score={issue.priority_score} breakdown={issue.priority_breakdown} compact />
      </div>

      <p className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 font-data text-[11px] text-slate">
        <span>{issue.affected_count} affected</span>
        <span aria-hidden="true">·</span>
        <span>{STATUS_LABELS[issue.status] ?? issue.status}</span>
        <span aria-hidden="true">·</span>
        <span>{timeAgo(issue.created_at)}</span>
        {issue.is_demo && (
          <span className="border border-asphalt/25 px-1.5 py-0.5 uppercase tracking-signage">
            Demo data
          </span>
        )}
      </p>
    </Link>
  );
}
