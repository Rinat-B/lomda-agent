import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const here = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(here, '..', '..');
// The sidecar started with: python -m agent.cli --serve --fake-llm --port 8765
const api = process.env.LOMDA_API || 'http://127.0.0.1:8765';

export default defineConfig({
  root: here,
  base: './',
  plugins: [react()],
  build: { outDir: path.join(here, 'dist'), emptyOutDir: true },
  server: {
    port: 5173,
    strictPort: true,
    // messages_he.json is imported from agent/assets
    fs: { allow: [repoRoot] },
    proxy: { '/api': { target: api, changeOrigin: false } },
  },
});
