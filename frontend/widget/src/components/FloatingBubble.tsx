/**
 * FloatingBubble — Bouton flottant 56x56
 * z-index max (2147483647), SVG inline, animation pulse
 */
interface FloatingBubbleProps {
  open: boolean;
  position: "bottom-right" | "bottom-left";
  pulse: boolean;
  onOpen: () => void;
  onClose: () => void;
}

export function FloatingBubble({
  open,
  position,
  pulse,
  onOpen,
  onClose,
}: FloatingBubbleProps) {
  const positionClass = position === "bottom-left" ? " zw-bubble--left" : "";
  const pulseClass = pulse ? " zw-bubble--pulse" : "";
  const className = `zw-bubble${positionClass}${pulseClass}`;

  const ariaLabel = open ? "Fermer le chat" : "Ouvrir le chat";

  return (
    <button
      type="button"
      className={className}
      aria-label={ariaLabel}
      aria-expanded={open}
      onClick={open ? onClose : onOpen}
    >
      {open ? (
        /* Croix — fermer */
        <svg
          width="20"
          height="20"
          viewBox="0 0 20 20"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M4 4L16 16M16 4L4 16"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      ) : (
        /* Icone chat — ouvrir */
        <svg
          width="24"
          height="24"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M20 2H4C2.9 2 2 2.9 2 4V22L6 18H20C21.1 18 22 17.1 22 16V4C22 2.9 21.1 2 20 2Z"
            fill="currentColor"
          />
        </svg>
      )}
    </button>
  );
}
