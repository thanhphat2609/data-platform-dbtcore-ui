import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `vite` (dev) and `vite preview` (built app, used by screenshots) both proxy /api to the API.
const proxy = { "/api": process.env.DBTUI_API_URL ?? "http://localhost:8000" };

export default defineConfig({
  plugins: [react()],
  server: { host: "0.0.0.0", port: 5173, proxy },
  preview: { proxy },
});
