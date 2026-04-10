/**
 * Frontend Vite configuration.
 *
 * This file configures the Vue plugin and a lightweight development
 * proxy so the frontend can call the FastAPI backend without handling
 * CORS manually during local development.
 */
import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

export default defineConfig({
  plugins: [vue()],
  server: {
    host: "127.0.0.1",
    port: 5174,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8013",
        changeOrigin: true,
      },
    },
  },
});
