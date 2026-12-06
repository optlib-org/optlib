import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {fileURLToPath} from 'node:url';

export default defineConfig(({mode}) => ({
  root: fileURLToPath(new URL('./local', import.meta.url)),
  publicDir: fileURLToPath(new URL('./public', import.meta.url)),
  base: mode === 'pages' ? (process.env.OPTLIB_BASE_PATH || process.env.STRATUM_BASE_PATH || '/optlib/') : '/',
  plugins: [react()],
  resolve: {alias: {'@': fileURLToPath(new URL('.', import.meta.url))}},
  // The release is stated once, in the repository's version.json, outside this folder.
  server: {fs: {allow: [fileURLToPath(new URL('.', import.meta.url)), fileURLToPath(new URL('../version.json', import.meta.url))]}},
  build: {
    outDir: fileURLToPath(new URL(mode === 'pages' ? './dist/pages' : './dist/local', import.meta.url)),
    emptyOutDir: true,
  },
}));
