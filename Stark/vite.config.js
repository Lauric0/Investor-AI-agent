import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const backend = {
  target: "http://localhost:8000",
  timeout: 30 * 60 * 1000,
  proxyTimeout: 30 * 60 * 1000,
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      "/chat": backend,
      "/files": backend,
      "/modeles": backend,
    },
  },
});