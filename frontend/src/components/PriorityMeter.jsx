/**
 * The Civic Priority Score, drawn as a painted hazard bar.
 *
 * Each filled segment is one scoring component at its true proportion of 100,
 * so the picture *is* the explanation — you can see that a score is high because
 * 31 people are affected, not because a model said so. The unpainted remainder
 * shows hazard stripes: how much headroom the issue still has.
 */
const SEGMENTS = [
  { key: "severity", tone: "bg-asphalt" },
  { key: "affected", tone: "bg-chevron" },
  { key: "verification", tone: "bg-verdigris" },
  { key: "age", tone: "bg-slate" },
  { key: "safety", tone: "bg-signal" },
];

export default function PriorityMeter({ score, breakdown, compact = false }) {
  const parts = SEGMENTS.map((segment) => ({
    ...segment,
    ...(breakdown?.[segment.key] ?? { points: 0, label: "" }),
  })).filter((part) => part.points > 0);

  const disputes = breakdown?.disputes;

  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="eyebrow">Civic priority</span>
        <span className="font-data text-2xl font-bold tabular-nums">
          {score}
          <span className="text-sm text-slate">/100</span>
        </span>
      </div>

      <div
        className="relative mt-2 flex h-3 w-full overflow-hidden border border-asphalt/15"
        role="meter"
        aria-valuenow={score}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`Civic priority score ${score} out of 100`}
      >
        <div className="hazard absolute inset-0" aria-hidden="true" />
        {parts.map((part) => (
          <div
            key={part.key}
            className={`relative ${part.tone}`}
            style={{ width: `${part.points}%` }}
            title={`${part.label} (+${part.points})`}
          />
        ))}
      </div>

      {!compact && (
        <dl className="mt-4 space-y-1.5">
          {parts.map((part) => (
            <div key={part.key} className="flex items-center gap-3 text-sm">
              <span
                className={`h-2.5 w-2.5 shrink-0 ${part.tone}`}
                aria-hidden="true"
              />
              <dt className="flex-1 text-slate">{part.label}</dt>
              <dd className="font-data tabular-nums">+{part.points}</dd>
            </div>
          ))}
          {disputes?.points < 0 && (
            <div className="flex items-center gap-3 text-sm">
              <span className="h-2.5 w-2.5 shrink-0 border border-signal" aria-hidden="true" />
              <dt className="flex-1 text-slate">{disputes.label}</dt>
              <dd className="font-data tabular-nums text-signal">{disputes.points}</dd>
            </div>
          )}
        </dl>
      )}
    </div>
  );
}
