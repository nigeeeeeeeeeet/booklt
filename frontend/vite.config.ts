import path from "path"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"
import { defineConfig } from "vite"

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  build: {
    // Django раздаёт собранный навбар через {% static 'navbar/...' %}
    outDir: "../static/navbar",
    emptyOutDir: true,
    rollupOptions: {
      output: {
        entryFileNames: "liquid-navbar.js",
        assetFileNames: "liquid-navbar.[ext]",
      },
    },
  },
})