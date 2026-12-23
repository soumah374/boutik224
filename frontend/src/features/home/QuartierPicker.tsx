import { useTranslation } from 'react-i18next';
import { cx } from '../../components/ui/cx';
import type { Commune } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { useHomeFilters } from './useHomeFilters';

/** Un seul choix : toute la ville, toute une commune, ou un de ses quartiers. */
export function QuartierPicker({
  communes,
  onChoose,
  hideLabel,
}: {
  communes: Commune[];
  /** Appelé avant le choix : une position encore attendue ne doit plus s'appliquer. */
  onChoose: () => void;
  /** Le titre de la section dit déjà « Votre quartier ». */
  hideLabel?: boolean;
}) {
  const { t } = useTranslation();
  const filters = useHomeFilters();
  const commune = communes.find((c) => c.code === filters.commune);
  const quartier = commune?.quartiers.find((q) => q.code === filters.quartier);
  const value = !commune ? '' : quartier ? `${commune.code}/${quartier.code}` : commune.code;

  return (
    <div className={styles.picker}>
      <label htmlFor="home-quartier" className={cx(hideLabel && 'sr-only')}>
        {t('home.where')}
      </label>
      <select
        id="home-quartier"
        value={value}
        onChange={(e) => {
          onChoose();
          const [chosen = '', area = ''] = e.target.value.split('/');
          filters.update({ commune: chosen, quartier: area });
        }}
      >
        <option value="">{t('home.anyCommune')}</option>
        {communes.map((c) => (
          <optgroup key={c.code} label={c.name}>
            <option value={c.code}>{t('home.wholeCommune', { commune: c.name })}</option>
            {c.quartiers.map((q) => (
              <option key={q.code} value={`${c.code}/${q.code}`}>
                {q.name}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </div>
  );
}
