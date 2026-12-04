import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import {Theme} from '@astryxdesign/core/theme';
import './globals.css';
import {themes, defaultThemeSlug} from '../astryx-themes.js';
import App from './App.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Theme theme={themes[defaultThemeSlug]} mode="dark">
      {/* 피클처럼 어두운 화면이 기본(테마 find는 밝음·어두움 둘 다 있다) */}
      <App />
    </Theme>
  </StrictMode>,
);
