import { lazy, Suspense } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { axe } from 'vitest-axe';
import '../../i18n';
import { ErrorBoundary } from './ErrorBoundary';

beforeEach(() => vi.spyOn(console, 'error').mockImplementation(() => undefined));
afterEach(() => vi.restoreAllMocks());

function Broken({ broken }: { broken: boolean }) {
  if (broken) throw new Error('boom');
  return <p>Contenu</p>;
}

describe('ErrorBoundary', () => {
  it('affiche le contenu quand tout va bien', () => {
    render(
      <ErrorBoundary>
        <p>Contenu</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText('Contenu')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('page à la demande introuvable : message en français et « Réessayer »', async () => {
    const onReload = vi.fn();
    const Missing = lazy(() =>
      Promise.reject(new TypeError('Failed to fetch dynamically imported module')),
    );
    const { container } = render(
      <ErrorBoundary onReload={onReload}>
        <Suspense fallback={<p>…</p>}>
          <Missing />
        </Suspense>
      </ErrorBoundary>,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Impossible d’afficher la page. Vérifiez votre réseau, puis réessayez.',
    );
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(onReload).toHaveBeenCalledTimes(1);
  });

  it('sans action fournie, « Réessayer » recharge l’application', async () => {
    const reload = vi.fn();
    vi.stubGlobal('location', { ...window.location, reload });
    render(
      <ErrorBoundary>
        <Broken broken />
      </ErrorBoundary>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(reload).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });

  it('hors ligne : dit que cet écran a besoin du réseau', () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false);
    render(
      <ErrorBoundary>
        <Broken broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('alert')).toHaveTextContent(
      'Hors ligne. Cet écran a besoin du réseau. Reconnectez-vous, puis réessayez.',
    );
  });

  it('oublie l’erreur quand on change de page', () => {
    const { rerender } = render(
      <ErrorBoundary resetKey="/a">
        <Broken broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole('alert')).toBeInTheDocument();
    rerender(
      <ErrorBoundary resetKey="/b">
        <Broken broken={false} />
      </ErrorBoundary>,
    );
    expect(screen.getByText('Contenu')).toBeInTheDocument();
  });
});
