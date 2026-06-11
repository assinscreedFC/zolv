// Vite library build — IIFE self-contained (React inline, zero external deps)
// Souverainete : bundle unique servi par FastAPI, aucun CDN, aucune ressource externe (RESEARCH Pitfall 4)
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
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
