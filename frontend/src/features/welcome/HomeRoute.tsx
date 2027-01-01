import { useState } from 'react';
import { useLocation, useNavigationType } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import HomePage from '../home/HomePage';
import { Welcome } from './Welcome';

interface HomeState {
  fromWelcome?: boolean;
  /** Renvoi d'une adresse inconnue : la personne suivait un lien. */
  redirected?: boolean;
}

/**
 * « / ». Première ouverture de l'accueil sur cet appareil : l'accueil des nouveaux venus à sa
 * place. La réponse est lue avant le premier affichage, qui ne clignote donc pas. Une adresse qui
 * porte des filtres ou une ancre est un lien direct.
 */
export default function HomeRoute() {
  const { welcome } = useServices();
  const { key, search, hash, state } = useLocation();
  const type = useNavigationType();
  const { fromWelcome, redirected } = (state ?? {}) as HomeState;
  const [welcomeAt] = useState(() =>
    !search && !hash && !redirected && welcome.due() ? key : null,
  );
  // Toute autre entrée d'historique (« Accueil », « Passer ») montre l'accueil habituel, sauf
  // l'ancre du lien d'évitement, qui ne quitte pas l'écran.
  if (welcomeAt !== null && (welcomeAt === key || hash)) return <Welcome />;
  return <HomePage focusTitle={Boolean(fromWelcome) && type !== 'POP'} />;
}
