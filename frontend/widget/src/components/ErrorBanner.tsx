/**
 * ErrorBanner — Bande d'erreur en haut du panel
 * transient: auto-dismiss 5s ; fatal: persistant
 */
import { useEffect, useState } from "react";

interface ErrorBannerProps {
  fatal?: boolean;
}

export function ErrorBanner({ fatal = false }: ErrorBannerProps) {
  const [visible, setVisible] = useState(true);

  // Auto-dismiss apres 5s pour les erreurs transitoires
  useEffect(() => {
    if (fatal) return;
    const timer = setTimeout(() => setVisible(false), 5000);
    return () => clearTimeout(timer);
  }, [fatal]);

  if (!visible) return null;

  return (
    <div className="zw-error-banner" role="alert">
      {fatal
        ? "Impossible de joindre le service. Vérifiez votre connexion et rechargez la page."
        : "Une erreur est survenue. Veuillez réessayer."}
    </div>
  );
}
