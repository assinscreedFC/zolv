/**
 * SendButton — 40x40 dans cible tactile 44x44
 * bg --z-accent, SVG fleche inline (zero egress), aria-label "Envoyer"
 */
interface SendButtonProps {
  disabled?: boolean;
  loading?: boolean;
  onClick?: () => void;
}

export function SendButton({ disabled, loading, onClick }: SendButtonProps) {
  return (
    <div className="zw-send-wrapper">
      <button
        type="button"
        className={`zw-send${loading ? " zw-send--loading" : ""}`}
        disabled={disabled || loading}
        aria-label="Envoyer"
        onClick={onClick}
      >
        {loading ? (
          /* Spinner SVG inline — zero egress */
          <svg
            width="18"
            height="18"
            viewBox="0 0 18 18"
            fill="none"
            aria-hidden="true"
          >
            <circle
              cx="9"
              cy="9"
              r="7"
              stroke="currentColor"
              strokeWidth="2"
              strokeDasharray="32"
              strokeDashoffset="8"
              strokeLinecap="round"
            />
          </svg>
        ) : (
          /* Fleche envoi SVG inline — zero egress */
          <svg
            width="18"
            height="18"
            viewBox="0 0 18 18"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M2 9L16 9M16 9L10 3M16 9L10 15"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        )}
      </button>
    </div>
  );
}
