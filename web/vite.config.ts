import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
const backendTarget = process.env.VAIKUNTH_API_TARGET || 'http://127.0.0.1:8000';
export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, strictPort: true, watch: { ignored: ['**/src-tauri/**'] }, proxy: { '/api': {target:backendTarget,ws:true} } },
  preview: { host: '127.0.0.1', port: 4173, proxy: { '/api': {target:backendTarget,ws:true} } }
});
