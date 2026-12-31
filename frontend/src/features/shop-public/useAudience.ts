/**
 * Fréquentation de la vitrine affichée (FE-023). Les envois partent sans que l'écran les attende
 * et leurs échecs sont ignorés : un compteur manqué ne regarde pas le visiteur. Rien n'est gardé
 * sur le téléphone ; le serveur écarte les répétitions.
 */
import { useCallback, useEffect, useRef } from 'react';
import type { components } from '../../api/generated/schema';
import { useServices } from '../../app/ServicesContext';
import type { ContactKind } from './ContactBar';

type Kind = components['schemas']['InteractionKindEnum'];

interface Options {
  enabled: boolean;
  /** La vitrine affichée vient d'être obtenue du serveur. */
  fromServer: boolean;
}

/**
 * Signale la vue, une fois pour ce composant (un par vitrine affichée), et rend de quoi signaler
 * un contact. Tant que la vue n'est pas partie, les contacts ne le sont pas non plus.
 */
export function useAudience(shopId: number, { enabled, fromServer }: Options) {
  const { api } = useServices();
  /** Gardé entre les deux effets de StrictMode. */
  const viewed = useRef(false);

  const report = useCallback(
    (kind: Kind) => {
      void api
        .POST('/api/v1/shops/{shop_id}/interactions/', {
          params: { path: { shop_id: shopId } },
          body: { kind },
          // La requête part même si l'appel ou WhatsApp met la page en arrière-plan.
          keepalive: true,
        })
        .catch(() => undefined);
    },
    [api, shopId],
  );

  useEffect(() => {
    if (!enabled || !fromServer || viewed.current) return;
    viewed.current = true;
    report('view');
  }, [enabled, fromServer, report]);

  return useCallback(
    (kind: ContactKind) => {
      if (viewed.current) report(kind);
    },
    [report],
  );
}
