import { LocateFixed } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import type { Commune } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { useHomeFilters } from './useHomeFilters';
import { useNearMe } from './useNearMe';

/**
 * `primary` : la recherche existe et la position la sert. Sinon le bouton ne fait que choisir le
 * quartier dans la liste : il est secondaire, et on le dit.
 */
export function QuartierPicker({ communes, primary }: { communes: Commune[]; primary: boolean }) {
  const { t } = useTranslation();
  const filters = useHomeFilters();
  const commune = communes.find((c) => c.code === filters.commune);
  const quartier = commune?.quartiers.find((q) => q.code === filters.quartier);
  const near = useNearMe(communes, (c, q) => filters.update({ commune: c, quartier: q }));

  const message = () => {
    const { state } = near;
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
  };

  return (
    <>
      <div className={styles.selects}>
        <div>
          <label htmlFor="home-commune">{t('home.commune')}</label>
          <select
            id="home-commune"
            value={commune?.code ?? ''}
            onChange={(e) => {
              near.cancel();
              filters.update({ commune: e.target.value, quartier: '' });
            }}
          >
            <option value="">{t('home.anyCommune')}</option>
            {communes.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor="home-quartier">{t('home.quartier')}</label>
          <select
            id="home-quartier"
            value={quartier?.code ?? ''}
            disabled={!commune}
            onChange={(e) => {
              near.cancel();
              filters.update({ quartier: e.target.value });
            }}
          >
            <option value="">{t('home.anyQuartier')}</option>
            {commune?.quartiers.map((q) => (
              <option key={q.code} value={q.code}>
                {q.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      <Button
        className={styles.near}
        variant={primary ? 'primary' : 'secondary'}
        icon={LocateFixed}
        loading={near.state.kind === 'locating'}
        loadingLabel={t('home.locating')}
        onClick={near.locate}
      >
        {t('home.nearMe')}
      </Button>
      {!primary && <p className={styles.note}>{t('home.nearUse')}</p>}
      <p className={styles.note}>{t('home.private')}</p>
      <p role="status" className={styles.status}>
        {message()}
      </p>
    </>
  );
}
