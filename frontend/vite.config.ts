import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// The API URL comes from VITE_API_URL (frontend/.env); nothing is hardcoded here.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, strictPort: true },
  preview: { port: 4173, strictPort: true },
  build: {
    outDir: 'dist', // must match "outputDirectory": "frontend/dist" in vercel.json
    sourcemap: true,
  },
});
