import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';

// Astryx는 미리 빌드된 CSS(astryx.css)로 쓰므로 StyleX 플러그인이 필요 없다.
export default defineConfig({
  plugins: [react()],
  // 개발 중에는 핀드 MCP 서버(python -m find.server --http)의 /api 로 넘긴다
  server: {proxy: {'/api': {target: 'http://127.0.0.1:8000', changeOrigin: true}}},
  build: {outDir: 'dist', emptyOutDir: true},
});
