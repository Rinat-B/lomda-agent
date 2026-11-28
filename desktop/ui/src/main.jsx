import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import { initBase, waitForSidecar } from './api.js';
import { t } from './i18n.js';
import './styles.css';

function Root() {
  const [health, setHealth] = useState(null);
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    document.title = t('app_title');
    initBase()
      .then(() => waitForSidecar((tries) => setSlow(tries > 40)))
      .then(setHealth)
      .catch(() => setSlow(true));
  }, []);
  if (!health) {
    return (
      <div className="splash">
        <span className="logo big" aria-hidden="true">ל</span>
        <p>{t('starting')}</p>
        {slow && <p className="muted">{t('network')}</p>}
      </div>
    );
  }
  return <App health={health} />;
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
