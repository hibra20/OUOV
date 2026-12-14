import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { takeSession } from './api';
import { App } from './App';
import { Recovery } from './components/Recovery';
import { restoreSettings } from './settings';
import './styles.css';

takeSession();

restoreSettings().then(() => createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Recovery>
      <App />
    </Recovery>
  </StrictMode>,
));
