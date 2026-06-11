/**
 * EscalationNotice — Bande d'information escalade
 * Affichee quand status="escalated" (event SSE escalated recu)
 */
export function EscalationNotice() {
  return (
    <div className="zw-escalation" role="status">
      {"Un humain va vous répondre. Nous vous contacterons dès que possible."}
    </div>
  );
}
