import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { CreditCard, House, Search, User } from 'lucide-react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { axe } from 'vitest-axe';
import { ApiError } from '../../api/errors';
import '../../i18n';
import { BottomNav } from './BottomNav';
import { DataTable, type Column } from './DataTable';

const items = [
  { to: '/', label: 'Accueil', icon: House },
  { to: '/recherche', label: 'Recherche', icon: Search },
  { to: '/cartes', label: 'Cartes', icon: CreditCard },
  { to: '/profil', label: 'Profil', icon: User },
];

describe('BottomNav', () => {
  it('quatre liens avec icône et mot, la page courante signalée', async () => {
    const { container } = render(
      <MemoryRouter initialEntries={['/cartes']}>
        <BottomNav items={items} />
        <Routes>
          <Route path="*" element={<p>page</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const nav = screen.getByRole('navigation', { name: 'Navigation principale' });
    const links = within(nav).getAllByRole('link');
    expect(links.map((l) => l.textContent)).toEqual(['Accueil', 'Recherche', 'Cartes', 'Profil']);
    for (const link of links) expect(link.querySelector('svg')).not.toBeNull();
    expect(screen.getByRole('link', { name: 'Cartes' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: 'Accueil' })).not.toHaveAttribute('aria-current');
    await userEvent.click(screen.getByRole('link', { name: 'Profil' }));
    expect(screen.getByRole('link', { name: 'Profil' })).toHaveAttribute('aria-current', 'page');
    expect(await axe(container, { rules: { region: { enabled: false } } })).toHaveNoViolations();
  });
});

interface Row {
  id: number;
  name: string;
  total: string;
}
const columns: Column<Row>[] = [
  { id: 'name', header: 'Annonce', render: (r) => r.name },
  { id: 'total', header: 'Vues', numeric: true, render: (r) => r.total },
];
const rows = [{ id: 1, name: 'Robe', total: '12' }];
const table = (props: Partial<React.ComponentProps<typeof DataTable<Row>>>) => (
  <DataTable<Row>
    caption="Annonces"
    columns={columns}
    rows={rows}
    rowKey={(r) => r.id}
    {...props}
  />
);

describe('DataTable', () => {
  it('légende, en-têtes, zone défilable au clavier', async () => {
    const { container } = render(table({}));
    expect(screen.getByRole('table', { name: 'Annonces' })).toBeInTheDocument();
    expect(screen.getAllByRole('columnheader').map((h) => h.textContent)).toEqual([
      'Annonce',
      'Vues',
    ]);
    expect(screen.getByRole('cell', { name: 'Robe' })).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Annonces' })).toHaveAttribute('tabindex', '0');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('« Charger plus » tant qu’il reste des lignes', async () => {
    const onLoadMore = vi.fn();
    const { rerender } = render(table({ hasMore: true, onLoadMore }));
    await userEvent.click(screen.getByRole('button', { name: 'Charger plus' }));
    expect(onLoadMore).toHaveBeenCalledTimes(1);
    rerender(table({ hasMore: true, loadingMore: true, onLoadMore }));
    expect(screen.getByRole('button', { name: 'Chargement…' })).toHaveAttribute(
      'aria-busy',
      'true',
    );
    rerender(table({ hasMore: false, onLoadMore }));
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('chargement, vide et erreur', async () => {
    const onRetry = vi.fn();
    const { rerender } = render(table({ loading: true, rows: [] }));
    expect(screen.getByRole('status', { name: 'Chargement' })).toBeInTheDocument();
    rerender(table({ rows: [] }));
    expect(screen.getByText('Aucune ligne à afficher.')).toBeInTheDocument();
    rerender(table({ rows: [], error: 'Pas de connexion.', onRetry }));
    expect(screen.getByRole('alert')).toHaveTextContent('Pas de connexion.');
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }));
    expect(onRetry).toHaveBeenCalled();
  });

  it('erreur annoncée une seule fois, et reconnexion quand réessayer ne peut plus aboutir', () => {
    const cause = new ApiError({ status: 0, code: 'http_error', message: 'x', reconnect: true });
    const { container } = render(
      table({ rows: [], error: 'Session perdue.', cause, onRetry: () => undefined }),
    );
    expect(container.querySelector('[role="alert"] [aria-live]')).toBeNull();
    expect(screen.getByRole('button', { name: 'Se reconnecter' })).toBeInTheDocument();
  });
});
