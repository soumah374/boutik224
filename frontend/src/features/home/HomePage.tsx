import { Clock, Search } from 'lucide-react';
import { lazy, Suspense, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { Skeleton } from '../../components/ui/Skeleton';
import { useCommunes, useTrades } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { QuartierPicker } from './QuartierPicker';
import { RefZone } from './RefZone';
import { TradeGrid } from './TradeGrid';
import { useHomeFilters } from './useHomeFilters';

interface Demo {
  Search: ComponentType;
  Listings: ComponentType;
}

// Recherche (BE-030) et annonces (BE-024) n'ont pas encore d'API : exemples en développement et
// avec `build:demo` seulement. La condition est écrite ici pour que la production ne les embarque pas.
const DEMO: Demo | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? {
        Search: lazy(() => import('../../demo/HomeDemo').then((m) => ({ default: m.DemoSearch }))),
        Listings: lazy(() =>
          import('../../demo/HomeDemo').then((m) => ({ default: m.DemoListings })),
        ),
      }
    : null;

export default function HomePage({ demo = DEMO }: { demo?: Demo | null }) {
  const { t } = useTranslation();
  const filters = useHomeFilters();
  const communes = useCommunes();
  const trades = useTrades();

  return (
    <main className={styles.home}>
      <h1 className={styles.title}>{t('home.title')}</h1>
      {demo ? (
        <Suspense fallback={<Skeleton lines={2} />}>
          <demo.Search />
        </Suspense>
      ) : (
        <p className={styles.searchSoon}>
          <Search size={24} />
          <span>{t('home.searchSoon')}</span>
        </p>
      )}
      <section aria-labelledby="home-where" className={styles.section}>
        <h2 id="home-where">{t('home.where')}</h2>
        <RefZone zone="communes" query={communes}>
          {(data) => <QuartierPicker communes={data} />}
        </RefZone>
      </section>
      <section aria-labelledby="home-trades" className={styles.section}>
        <h2 id="home-trades">{t('home.trades')}</h2>
        <RefZone zone="trades" query={trades}>
          {(data) => (
            <TradeGrid
              trades={data}
              selected={demo ? filters.metier : ''}
              onSelect={demo ? (metier) => filters.update({ metier }) : undefined}
            />
          )}
        </RefZone>
      </section>
      <section aria-labelledby="home-listings" className={styles.section}>
        <h2 id="home-listings">{t('home.listings')}</h2>
        {demo ? (
          <Suspense fallback={<Skeleton lines={4} />}>
            <demo.Listings />
          </Suspense>
        ) : (
          <p className={styles.listingsSoon}>
            <Clock size={32} />
            <span>{t('home.listingsSoon')}</span>
          </p>
        )}
      </section>
    </main>
  );
}
