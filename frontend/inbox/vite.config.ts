// Vite SPA build — inbox humaine (admin-inbox)
// Base /admin-inbox/ pour le serveur FastAPI StaticFiles mount
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "dist",
  },
  base: "/admin-inbox/",
});
