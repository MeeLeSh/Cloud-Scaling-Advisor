import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Адрес бэкенда для режима разработки. Запросы /api/* фронтенд шлёт на свой же адрес,
// а dev-сервер пересылает их сюда — поэтому в браузере нет проблем с CORS.
const API_TARGET = process.env.VITE_API_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: { "/api": { target: API_TARGET, changeOrigin: true } },
  },
});
