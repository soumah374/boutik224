import { lazy, Suspense, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { Store } from 'lucide-react';
import { Link } from 'react-router-dom';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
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
      <div className={styles.intro}>
        <h1 className={styles.title}>{t(demo ? 'home.title' : 'home.titleNoSearch')}</h1>
        {demo && (
          <Suspense fallback={<Skeleton lines={2} />}>
            <demo.Search />
          </Suspense>
        )}
        <section aria-labelledby="home-where" className={styles.section}>
          <h2 id="home-where">{t('home.where')}</h2>
          <RefZone zone="communes" query={communes}>
            {(data) => <QuartierPicker communes={data} primary={demo !== null} />}
          </RefZone>
        </section>
      </div>
      <div className={styles.feed}>
        <section aria-labelledby="home-trades" className={styles.section}>
          <h2 id="home-trades">{t('home.trades')}</h2>
          {!demo && <p className={styles.soon}>{t('home.soon')}</p>}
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
        {demo && (
          <section aria-labelledby="home-listings" className={styles.section}>
            <h2 id="home-listings">{t('home.listings')}</h2>
            <Suspense fallback={<Skeleton lines={4} />}>
              <demo.Listings />
            </Suspense>
          </section>
        )}
        {/* Sans recherche ni annonces, la chose qu'on peut vraiment faire ici. */}
        {!demo && (
          <section aria-labelledby="home-pro" className={cx(styles.section, styles.pro)}>
            <h2 id="home-pro">{t('home.pro.title')}</h2>
            <p>{t('home.pro.text')}</p>
            <Link
              to="/vitrine/nouvelle"
              data-primary="true"
              className={cx(button.button, button.primary, styles.proAction)}
            >
              <Store size={22} />
              <span>{t('home.pro.action')}</span>
            </Link>
          </section>
        )}
      </div>
    </main>
  );
}
