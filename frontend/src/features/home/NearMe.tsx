import { MapPin } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import type { Commune } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { useHomeFilters } from './useHomeFilters';
import type { NearState } from './useNearMe';

/** Ce qu'il y a à dire du quartier : résultat de la position, sinon le choix fait. */
function useMessage(communes: Commune[], state: NearState) {
  const { t } = useTranslation();
  const filters = useHomeFilters();
  const commune = communes.find((c) => c.code === filters.commune);
  const quartier = commune?.quartiers.find((q) => q.code === filters.quartier);
  const chosen = quartier && commune && { quartier: quartier.name, commune: commune.name };
  if (state.kind === 'found' && chosen && state.quartier === quartier.code) {
    return t('home.geo.found', chosen);
  }
  if (state.kind === 'denied') return t('home.geo.denied');
  if (state.kind === 'failed') return t('home.geo.failed');
  if (state.kind === 'unsupported') return t('home.geo.unsupported');
  if (state.kind === 'far') return t('home.geo.far');
  if (state.kind === 'imprecise') return t('home.geo.imprecise');
  return chosen ? t('home.chosen', chosen) : '';
}

export function NearButton({ state, locate }: { state: NearState; locate: () => void }) {
  const { t } = useTranslation();
  return (
    <Button
      variant="secondary"
      icon={MapPin}
      className={styles.near}
      loading={state.kind === 'locating'}
      loadingLabel={t('home.locating')}
      onClick={locate}
    >
      {t('home.nearMe')}
    </Button>
  );
}

export function NearStatus({ communes, state }: { communes: Commune[]; state: NearState }) {
  return (
    <p role="status" className={styles.status}>
      {useMessage(communes, state)}
    </p>
  );
}
