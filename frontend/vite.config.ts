/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies API calls to the FastAPI backend, so the browser only talks to :5189.
const backend = "http://127.0.0.1:8089";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5189,
    strictPort: true,
    proxy: {
      "/api": backend,
      "/mock-crm": backend,
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
    css: false,
  },
});
