export default function LocationAlertModal({ isOpen, onClose, onRetry }) {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-asphalt/80 backdrop-blur-sm p-4 animate-fade-in">
      <div className="plate max-w-md w-full border-2 border-signal bg-paint p-6 shadow-2xl">
        <div className="flex items-center gap-3 text-signal">
          <svg
            className="h-7 w-7 flex-shrink-0"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
            />
          </svg>
          <h3 className="font-display text-lg font-extrabold uppercase tracking-signage text-asphalt">
            Location Not Traced
          </h3>
        </div>

        <p className="mt-3 text-sm text-slate leading-relaxed">
          AskMyCity requires your exact device GPS coordinates to identify the responsible civic
          authority and check for duplicate neighborhood issues.
        </p>

        <div className="mt-4 border-l-2 border-chevron bg-chevron/10 p-3 text-xs text-asphalt">
          <p className="font-semibold">How to fix:</p>
          <ul className="mt-1 list-disc list-inside space-y-1 text-slate">
            <li>Ensure device Location / GPS is turned ON.</li>
            <li>Allow location access in your browser settings.</li>
            <li>Use the live in-browser camera directly on-site.</li>
          </ul>
        </div>

        <div className="mt-6 flex flex-col sm:flex-row gap-2">
          {onRetry && (
            <button
              type="button"
              className="btn-primary flex-1 justify-center"
              onClick={() => {
                onClose();
                onRetry();
              }}
            >
              Retry Location Access
            </button>
          )}
          <button
            type="button"
            className="btn-ghost flex-1 justify-center border border-asphalt/20"
            onClick={onClose}
          >
            Dismiss
          </button>
        </div>
      </div>
    </div>
  );
}
