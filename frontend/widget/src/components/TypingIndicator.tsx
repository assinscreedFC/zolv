/**
 * TypingIndicator — 3 dots animes pendant le streaming SSE
 * Affiche streamingLabel si present (avant le premier token),
 * sinon les 3 dots uniquement.
 */
interface TypingIndicatorProps {
  label?: string;
}

export function TypingIndicator({ label }: TypingIndicatorProps) {
  return (
    <div className="zw-typing-wrapper">
      <div
        className="zw-typing-bubble"
        role="status"
        aria-label={"L'agent est en train de rédiger une réponse"}
      >
        <div className="zw-typing">
          <span className="zw-typing__dot" />
          <span className="zw-typing__dot" />
          <span className="zw-typing__dot" />
        </div>
        {label && <span className="zw-typing__label">{label}</span>}
      </div>
    </div>
  );
}
