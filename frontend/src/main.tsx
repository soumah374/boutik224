import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { AppProviders } from './app/AppProviders';
import { createServices } from './app/services';
import { ErrorBoundary } from './components/ui/ErrorBoundary';
import './i18n';
import './styles/tokens.css';
import './styles/fonts.css';
import './styles/base.css';
import './styles.css';
import { AppRoutes } from './routes/AppRoutes';

const services = createServices();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* Dernier filet : les routes ont leur propre garde, réinitialisé à chaque page. */}
    <ErrorBoundary>
      {/* C'est `AppRoutes` qui diffère l'affichage, pour savoir qu'une page est attendue. */}
      <BrowserRouter useTransitions={false}>
        <AppProviders services={services}>
          <AppRoutes />
        </AppProviders>
      </BrowserRouter>
    </ErrorBoundary>
  </StrictMode>,
);
