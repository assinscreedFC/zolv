// Vite library build — IIFE self-contained (React inline, zero external deps)
// Souverainete : bundle unique servi par FastAPI, aucun CDN, aucune ressource externe (RESEARCH Pitfall 4)
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // Vite lib mode ne remplace PAS process.env.NODE_ENV → React/ReactDOM gardent
  // des refs `process.env` brutes → `process is not defined` dans l'IIFE navigateur
  // → l'IIFE plante avant de monter le widget. On le definit explicitement.
  define: {
    "process.env.NODE_ENV": JSON.stringify("production"),
    "process.env": "{}",
  },
  build: {
    lib: {
      entry: "src/main.tsx",
      name: "ZolvWidget",
      fileName: "widget",
      formats: ["iife"],
    },
    rollupOptions: {
      // React inline dans le bundle — pas de dependances externes
      // Le bundle est self-contained pour l'embed tiers (Pitfall 4 RESEARCH)
      external: [],
      output: {
        inlineDynamicImports: true,
      },
    },
    // cssCodeSplit false — la CSS est geree via ?inline dans main.tsx (injection shadow root)
    cssCodeSplit: false,
  },
});
