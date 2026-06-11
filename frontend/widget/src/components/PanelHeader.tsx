/**
 * PanelHeader — En-tete du panel avec titre et bouton close
 */
interface PanelHeaderProps {
  title: string;
  onClose: () => void;
}

export function PanelHeader({ title, onClose }: PanelHeaderProps) {
  return (
    <div className="zw-header">
      <h1 className="zw-header__title">{title}</h1>
      <button
        type="button"
        className="zw-header__close"
        aria-label="Fermer le chat"
        onClick={onClose}
      >
        {/* SVG X inline — zero egress */}
        <svg
          width="16"
          height="16"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M2 2L14 14M14 2L2 14"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          />
        </svg>
      </button>
    </div>
  );
}
