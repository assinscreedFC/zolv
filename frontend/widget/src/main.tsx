/**
 * Zolv Widget — Point d'entree IIFE
 *
 * IMPORTANT (RESEARCH Pitfall 5) : document.currentScript DOIT etre lu
 * au niveau de l'execution synchrone de l'IIFE, avant tout await ou
 * dynamic import. Apres un await, currentScript est null.
 *
 * Pattern : lire le script en haut -> fermer sur les variables -> mount()
 */
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import tokensStyles from "./styles/tokens.css?inline";
import widgetStyles from "./styles/widget.css?inline";
import type { WidgetConfig } from "./types";
import { Widget } from "./Widget";

// Lecture synchrone des data-attributes (Pitfall 5 — avant tout await)
const _currentScript = document.currentScript as HTMLScriptElement | null;

function readConfig(): WidgetConfig {
  const script = _currentScript;
  return {
    apiBase: script?.dataset.api ?? "",
    accent: script?.dataset.accent ?? "#2563EB",
    accentFg: script?.dataset.accentFg ?? "#FFFFFF",
    title: script?.dataset.title ?? "Support",
    position:
      (script?.dataset.position as "bottom-right" | "bottom-left") ??
      "bottom-right",
  };
}

function mount(): void {
  const config = readConfig();

  // Creer l'host element dans document.body
  const host = document.createElement("div");
  host.id = "zolv-widget-host";
  document.body.appendChild(host);

  // Shadow DOM mode open — screen readers peuvent traverser (WCAG)
  // T-05-19 : isolation CSS totale vis-a-vis de la page hote
  const shadow = host.attachShadow({ mode: "open" });

  // Injecter les styles dans le shadow root :
  // 1. Override des custom properties accent (depuis data-attributes)
  // 2. tokens.css (design tokens — :host variables)
  // 3. widget.css (styles composants .zw-*)
  // Note : ?inline importe la CSS comme string (RESEARCH Pattern 5)
  const style = document.createElement("style");
  style.textContent = `
    :host {
      --z-accent: ${config.accent};
      --z-accent-fg: ${config.accentFg};
    }
    ${tokensStyles}
    ${widgetStyles}
  `;
  shadow.appendChild(style);

  // Point de montage React dans le shadow root
  // React 18 attache ses event listeners au container (pas a document)
  // => les events dans le shadow root fonctionnent correctement (RESEARCH A3)
  const mountPoint = document.createElement("div");
  shadow.appendChild(mountPoint);

  // Imports STATIQUES (React/ReactDOM/Widget bundlés dans l'IIFE) — un build IIFE
  // mono-fichier ne supporte pas le code-splitting : un import() dynamique échoue
  // au runtime (specifier "react" non résolu) et la bulle ne monte jamais.
  const root = createRoot(mountPoint);
  root.render(
    createElement(Widget, {
      apiBase: config.apiBase,
      title: config.title,
      position: config.position,
    })
  );
}

// Gestion DOMContentLoaded (si le script est en <head>)
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", mount);
} else {
  mount();
}
