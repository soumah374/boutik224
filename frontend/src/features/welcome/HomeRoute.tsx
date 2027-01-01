import { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import HomePage from '../home/HomePage';
import { FILTERS } from '../home/useHomeFilters';
import Welcome from './Welcome';

/** Seule ancre de l'application sur cet écran : le lien d'évitement. */
const CONTENT = '#contenu';

/**
 * « / ». Première ouverture de l'accueil sur cet appareil : l'accueil des nouveaux venus à sa
 * place. La réponse est lue avant le premier affichage, qui ne clignote donc pas. Une adresse qui
 * porte un filtre ou une ancre de l'application est un lien direct ; un paramètre de suivi ajouté
 * par un réseau social ne l'est pas.
 */
export default function HomeRoute() {
  const { welcome } = useServices();
  const { key, search, hash, state } = useLocation();
  const [welcomeAt, setWelcomeAt] = useState(() => {
    const params = new URLSearchParams(search);
    const direct =
      hash === CONTENT ||
      FILTERS.some((name) => params.has(name)) ||
      // Renvoi d'une adresse inconnue : la personne suivait un lien.
      Boolean((state as { redirected?: boolean } | null)?.redirected);
    return !direct && welcome.due() ? key : null;
  });
  // Ouvert tant que son entrée d'historique est affichée, ancre du lien d'évitement comprise.
  const open = welcomeAt !== null && (welcomeAt === key || hash === CONTENT);
  // Une autre entrée l'a remplacé (« Passer », « Accueil ») : oublié pour de bon, sans quoi une
  // ancre ou un retour le rouvrirait.
  if (!open && welcomeAt !== null) setWelcomeAt(null);
  return open ? <Welcome /> : <HomePage />;
}
