import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Inbox, Plus } from 'lucide-react';
import { axe } from 'vitest-axe';
import '../../i18n';
import { EmptyState } from './EmptyState';
import { OfflineBanner } from './OfflineBanner';
import { Skeleton } from './Skeleton';
import { Toast } from './Toast';

afterEach(() => vi.useRealTimers());

describe('Toast', () => {
  it('succès : annoncé poliment, puis disparaît', () => {
    vi.useFakeTimers();
    const onClose = vi.fn();
    render(<Toast open kind="success" message="Annonce publiée." onClose={onClose} />);
    expect(screen.getByRole('status')).toHaveTextContent('Annonce publiée.');
    act(() => vi.advanceTimersByTime(6000));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('erreur : alerte qui reste jusqu’à la fermeture', async () => {
    const onClose = vi.fn();
    const { container } = render(
      <Toast open kind="error" message="Envoi impossible." onClose={onClose} duration={1} />,
    );
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.getByRole('alert')).toHaveTextContent('Envoi impossible.');
    expect(onClose).not.toHaveBeenCalled();
    expect(await axe(container)).toHaveNoViolations();
    await userEvent.click(screen.getByRole('button', { name: 'Fermer' }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it('ne disparaît pas tant que le focus est dessus', () => {
    vi.useFakeTimers();
    const onClose = vi.fn();
    render(<Toast open kind="info" message="Info." onClose={onClose} />);
    act(() => screen.getByRole('button', { name: 'Fermer' }).focus());
    act(() => vi.advanceTimersByTime(20_000));
    expect(onClose).not.toHaveBeenCalled();
  });

  it('la zone d’annonce existe avant le message', () => {
    render(<Toast open={false} kind="success" message="x" onClose={() => undefined} />);
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
  });
});

describe('Skeleton', () => {
  it('annonce le chargement', async () => {
    const { container } = render(<Skeleton lines={3} />);
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
    expect(container.querySelectorAll('[aria-hidden="true"]')).toHaveLength(3);
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('EmptyState', () => {
  it('titre, explication, action et motif', async () => {
    const onClick = vi.fn();
    const { container } = render(
      <EmptyState
        icon={Inbox}
        title="Aucune annonce"
        text="Publiez votre première annonce."
        action={{ label: 'Publier', icon: Plus, onClick }}
      />,
    );
    expect(screen.getByRole('heading', { name: 'Aucune annonce' })).toBeInTheDocument();
    expect(container.querySelector('pattern')).not.toBeNull();
    await userEvent.click(screen.getByRole('button', { name: 'Publier' }));
    expect(onClick).toHaveBeenCalled();
    expect(await axe(container)).toHaveNoViolations();
  });
});

describe('OfflineBanner', () => {
  const setOnline = (value: boolean) => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(value);
    act(() => void window.dispatchEvent(new Event(value ? 'online' : 'offline')));
  };
  afterEach(() => vi.restoreAllMocks());

  it('apparaît sans réseau, disparaît au retour', () => {
    render(<OfflineBanner />);
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
    setOnline(false);
    expect(screen.getByRole('status')).toHaveTextContent('Hors ligne');
    expect(screen.getByRole('status').querySelector('svg')).not.toBeNull();
    setOnline(true);
    expect(screen.getByRole('status')).toBeEmptyDOMElement();
  });
});
