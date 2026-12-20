
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],

  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,

    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },

  // Autorizar el dominio temporal de Cloudflare
  preview: {
    allowedHosts: [
      "tampa-instant-joel-assist.trycloudflare.com",
      ...(process.env.CLOUDFLARE_PREVIEW_HOST ? [process.env.CLOUDFLARE_PREVIEW_HOST] : []),
    ],
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
