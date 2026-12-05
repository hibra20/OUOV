import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { takeSession } from './api';
import { App } from './App';
import { Recovery } from './components/Recovery';
import './styles.css';

takeSession();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Recovery>
      <App />
    </Recovery>
  </StrictMode>,
);
