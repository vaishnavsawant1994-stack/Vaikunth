import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
const backendTarget = process.env.VAIKUNTH_API_TARGET || 'http://127.0.0.1:8000';
export default defineConfig({
  plugins: [react()],
  // WebView2 profiles and isolated package fixtures live under web/.local. They
  // are application data rather than source and can contain locked SQLite or
  // Chromium databases that make chokidar terminate the shared dev server.
  server: { host: '127.0.0.1', port: 5173, strictPort: true, watch: { ignored: ['**/src-tauri/**', '**/.local/**'] }, proxy: { '/api': {target:backendTarget,ws:true} } },
  preview: { host: '127.0.0.1', port: 4173, proxy: { '/api': {target:backendTarget,ws:true} } }
});
