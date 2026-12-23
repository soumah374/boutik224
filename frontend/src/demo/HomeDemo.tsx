/** Recherche et annonces d'exemple de l'accueil. Jamais livrées en production. */
import { ChevronDown, Info, RotateCcw, Search, SearchX } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { ListingCard } from '../components/ui/ListingCard';
import { useHomeFilters } from '../features/home/useHomeFilters';
import { useCommunes } from '../features/shop/referentialsApi';
import { TradeIcon } from '../features/home/tradeIcons';
import i18n from '../i18n';
import texts from './home.json';
import styles from './HomeDemo.module.css';
import { demoHomeListings } from './homeListings';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

const PAGE = 4;

/** Comparaison sans majuscules ni accents. */
const plain = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();

export function DemoSearch() {
  const { t } = useTranslation();
  const { q, update } = useHomeFilters();
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);

  return (
    <form
      role="search"
      className={styles.search}
      onSubmit={(event) => {
        event.preventDefault();
        update({ q: text.trim() });
      }}
    >
      <label htmlFor="home-search" className="sr-only">
        {t('demoHome.search')}
      </label>
      <input
        id="home-search"
        type="search"
        className={styles.input}
        value={text}
        placeholder={t('demoHome.searchHint')}
        onChange={(e) => setText(e.target.value)}
      />
      <Button type="submit" variant="secondary" icon={Search} className={styles.submit}>
        {t('demoHome.search')}
      </Button>
    </form>
  );
}

export function DemoListings() {
  const { t } = useTranslation();
  const { q, metier, update, ...chosen } = useHomeFilters();
  // Comme les listes : une commune ou un quartier inconnus valent « Toute la ville ».
  const communes = useCommunes().data;
  const commune = communes?.find((c) => c.code === chosen.commune);
  const quartier = commune?.quartiers.find((item) => item.code === chosen.quartier);
  const [pages, setPages] = useState(1);
  const matching = demoHomeListings.filter(
    (item) =>
      (!q || plain(`${item.title} ${item.place}`).includes(plain(q))) &&
      (!metier || item.trades.includes(metier)) &&
      (!commune || item.commune === commune.code) &&
      (!quartier || item.quartier === quartier.code),
  );
  const shown = matching.slice(0, pages * PAGE);

  return (
    <>
      <p className={styles.marker}>
        <Info size={22} />
        <strong>{t('demoHome.marker')}</strong>
        <span>{t('demoHome.explain')}</span>
      </p>
      {matching.length === 0 ? (
        <EmptyState
          icon={SearchX}
          headingLevel={3}
          title={t('demoHome.emptyTitle')}
          text={t('demoHome.emptyText')}
          action={{
            label: t('demoHome.showAll'),
            icon: RotateCcw,
            onClick: () => update({ q: '', metier: '', commune: '', quartier: '' }),
          }}
        />
      ) : (
        <ul className={styles.list}>
          {shown.map((item) => (
            <li key={item.id}>
              <ListingCard
                href={`/annonces/demo-${item.id}`}
                title={item.title}
                price={item.price}
                place={item.place}
                placeholderIcon={<TradeIcon code={item.trades[0]!} />}
              />
            </li>
          ))}
        </ul>
      )}
      {matching.length > shown.length && (
        <Button
          variant="secondary"
          icon={ChevronDown}
          className={styles.more}
          onClick={() => setPages(pages + 1)}
        >
          {t('ui.loadMore')}
        </Button>
      )}
    </>
  );
}
