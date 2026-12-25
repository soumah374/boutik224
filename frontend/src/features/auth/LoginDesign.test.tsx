import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { axe } from 'vitest-axe';
import '../../i18n';
import { API, server } from '../../test/server';
import { renderApp } from '../../test/render';

const PHONE = 'Numéro de téléphone';
const primaries = (root: HTMLElement) => root.querySelectorAll('main [data-variant="primary"]');

async function toCodeStep() {
  const user = userEvent.setup();
  const view = renderApp('/connexion');
  await user.type(await screen.findByLabelText(PHONE), '622 12 34 56');
  await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
  const input = await screen.findByLabelText<HTMLInputElement>('Code reçu par SMS');
  return { ...view, user, input };
}

describe('Connexion : présentation de la maquette', () => {
  it('situe la personne : étape « Numéro », puis « Code »', async () => {
    renderApp('/connexion');
    await screen.findByLabelText(PHONE);
    const steps = screen.getByRole('list', { name: 'Étapes de la connexion' });
    const [phone, code] = within(steps).getAllByRole('listitem');
    expect(phone).toHaveTextContent('Numéro');
    expect(phone).toHaveAttribute('aria-current', 'step');
    expect(code).not.toHaveAttribute('aria-current');
  });

  it('à l’étape du code : titre, étape courante, une seule action principale, sans violation axe', async () => {
    const { container } = await toCodeStep();
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Saisissez votre code');
    const steps = screen.getByRole('list', { name: 'Étapes de la connexion' });
    expect(within(steps).getAllByRole('listitem')[1]).toHaveAttribute('aria-current', 'step');
    expect(primaries(container)).toHaveLength(1);
    expect(await axe(container)).toHaveNoViolations();
  });

  it('l’indicatif +224 est affiché et lu ; un numéro collé avec lui n’est pas doublé', async () => {
    let body: unknown;
    server.use(
      http.post(`${API}/api/v1/auth/otp/`, async ({ request }) => {
        body = await request.json();
        return HttpResponse.json({ expires_in: 300 }, { status: 202 });
      }),
    );
    const user = userEvent.setup();
    const { container } = renderApp('/connexion');
    const input = await screen.findByLabelText(PHONE);
    expect(screen.getByText('+224')).toBeInTheDocument();
    expect(input).toHaveAccessibleDescription(/Indicatif \+224.*annule un code déjà reçu/);
    expect(primaries(container)).toHaveLength(1);
    await user.click(input);
    await user.paste('+224 622 12 34 56');
    expect(input).toHaveValue('622 12 34 56');
    await user.click(screen.getByRole('button', { name: 'Recevoir le code' }));
    await waitFor(() => expect(body).toEqual({ phone: '622 12 34 56' }));
  });

  it('un seul champ pour le code, dessiné en six cases ; un code collé est accepté', async () => {
    const { container, user, input } = await toCodeStep();
    expect(container.querySelectorAll('main input')).toHaveLength(1);
    expect(input).toHaveAttribute('autocomplete', 'one-time-code');
    expect(input.parentElement!.querySelectorAll('[aria-hidden] > span')).toHaveLength(6);
    expect(input).toHaveFocus();
    await user.paste('Votre code : 048 213');
    expect(input).toHaveValue('048213');
  });

  it('une erreur est annoncée une seule fois et reliée au champ', async () => {
    const { user, input } = await toCodeStep();
    await user.type(input, '12');
    await user.click(screen.getByRole('button', { name: 'Se connecter' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Le code compte 6 chiffres.');
    expect(alert.closest('[aria-live]')).toBeNull();
    expect(input).toBeInvalid();
    expect(input).toHaveAccessibleDescription(/622 12 34 56.*Le code compte 6 chiffres/);
  });
});
