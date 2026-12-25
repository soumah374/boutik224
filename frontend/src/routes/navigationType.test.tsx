/** FE-016 : l'écran différé garde le type de navigation, que « Mes cartes » et l'accueil lisent. */
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import '../i18n';
import { renderApp } from '../test/render';

const list = () => screen.findByRole('list', { name: /cartes/i });
const focused = () => (document.activeElement as HTMLElement).dataset.card;

async function openFirstCard() {
  const user = userEvent.setup();
  const view = renderApp('/cartes');
  const card = (await list()).querySelector<HTMLElement>('[data-card]')!;
  const id = card.dataset.card!;
  await user.click(card);
  await screen.findByRole('link', { name: /Toutes mes cartes/ });
  return { ...view, user, id };
}

it('retour du téléphone : le focus revient à la carte ouverte', async () => {
  const { back, id } = await openFirstCard();
  await back();
  await list();
  await waitFor(() => expect(focused()).toBe(id));
});

it('arrivée par la navigation : rien ne se déplace', async () => {
  const { user } = await openFirstCard();
  await user.click(screen.getAllByRole('link', { name: 'Accueil' })[0]!);
  await screen.findByRole('heading', { level: 1 });
  await user.click(screen.getAllByRole('link', { name: 'Mes cartes' })[0]!);
  await list();
  expect(focused()).toBeUndefined();
});
