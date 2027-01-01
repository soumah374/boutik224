import { MapPin } from 'lucide-react';
import { lazy, Suspense, useEffect, useRef, type ComponentType, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { cx } from '../../components/ui/cx';
import { Skeleton } from '../../components/ui/Skeleton';
import { BRAND_NAME } from '../../config/brand';
import { useCommunes, useTrades } from '../shop/referentialsApi';
import styles from './Home.module.css';
import { NearButton, NearStatus } from './NearMe';
import { QuartierPicker } from './QuartierPicker';
import { RefZone } from './RefZone';
import { TradeGrid } from './TradeGrid';
import { useHomeFilters } from './useHomeFilters';
import { useNearMe } from './useNearMe';

interface Demo {
  Search: ComponentType;
  Panel: ComponentType;
  Artisans: ComponentType<{ action: ReactNode }>;
  Listings: ComponentType;
}

const part = <K extends 'DemoSearch' | 'DemoPanel' | 'DemoListings'>(name: K) =>
  lazy(() => import('../../demo/HomeDemo').then((m) => ({ default: m[name] })));

// Recherche (BE-030) et annonces (BE-024) n'ont pas encore d'API : exemples en développement et
// avec `build:demo` seulement. La condition est écrite ici pour que la production ne les embarque pas.
const DEMO: Demo | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? {
        Search: part('DemoSearch'),
        Panel: part('DemoPanel'),
        Artisans: lazy(() =>
          import('../../demo/HomeDemo').then((m) => ({ default: m.DemoArtisans })),
        ),
        Listings: part('DemoListings'),
      }
    : null;

interface Props {
  demo?: Demo | null;
  /** Annonce le titre à l'arrivée (l'accueil des nouveaux venus vient d'être fermé). */
  focusTitle?: boolean;
}

export default function HomePage({ demo = DEMO, focusTitle = false }: Props) {
  const { t } = useTranslation();
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (focusTitle) title.current?.focus();
  }, [focusTitle]);
  const filters = useHomeFilters();
  const communes = useCommunes();
  const trades = useTrades();
  const list = communes.data ?? [];
  const near = useNearMe(list, (commune, quartier) => filters.update({ commune, quartier }));

  const picker = (
    <RefZone zone="communes" query={communes}>
      {(data) => <QuartierPicker communes={data} onChoose={near.cancel} hideLabel={!demo} />}
    </RefZone>
  );
  const nearButton = list.length > 0 && <NearButton state={near.state} locate={near.locate} />;
  const status = <NearStatus communes={list} state={near.state} />;

  const intro = (
    <>
      <p className={styles.place}>
        <MapPin size={20} />
        {t('home.city')}
      </p>
      <h1 ref={title} tabIndex={-1} className={styles.title}>
        {t(demo ? 'home.title' : 'home.titleNoSearch')}
      </h1>
      <p className={styles.lead}>{t(demo ? 'home.lead' : 'home.leadNoSearch')}</p>
    </>
  );

  const crafts = (
    <section aria-labelledby="home-trades" className={styles.section}>
      <h2 id="home-trades">{t(demo ? 'home.chooseTrade' : 'home.trades')}</h2>
      <p className={styles.sub}>{t(demo ? 'home.chooseTradeLead' : 'home.soon')}</p>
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
  );

  // Discret : l'accueil des nouveaux venus se revoit d'ici.
  const discover = (
    <p className={styles.discover}>
      <Link to="/bienvenue">{t('home.discover', { brand: BRAND_NAME })}</Link>
    </p>
  );

  // Sans recherche ni annonces, les métiers passent devant : c'est ce qu'il y a à voir. Le choix
  // du quartier, qui ne sert encore à rien d'autre, vient après.
  if (!demo) {
    return (
      <main className={`${styles.home} ${styles.plain}`}>
        {intro}
        {crafts}
        <section aria-labelledby="home-where" className={styles.section}>
          <h2 id="home-where">{t('home.where')}</h2>
          <div className={styles.card}>
            {picker}
            {nearButton}
            {list.length > 0 && (
              <>
                <p className={styles.note}>{t('home.nearUse')}</p>
                <p className={styles.note}>{t('home.private')}</p>
                {status}
              </>
            )}
          </div>
        </section>
        {discover}
      </main>
    );
  }

  return (
    <main className={styles.home}>
      <div className={styles.hero}>
        <div>
          {intro}
          <div className={cx(styles.card, styles.searchCard)}>
            <Suspense fallback={<Skeleton lines={2} />}>
              <demo.Search />
            </Suspense>
            {picker}
          </div>
        </div>
        <Suspense fallback={null}>
          <demo.Panel />
        </Suspense>
      </div>
      {crafts}
      <Suspense fallback={<Skeleton lines={4} />}>
        <demo.Artisans
          action={
            <div className={styles.nearBlock}>
              {nearButton}
              {status}
              {near.state.kind !== 'idle' && <p className={styles.note}>{t('home.private')}</p>}
            </div>
          }
        />
        <demo.Listings />
      </Suspense>
      {discover}
    </main>
  );
}
