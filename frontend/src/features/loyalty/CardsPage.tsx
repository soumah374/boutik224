import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CloudOff } from 'lucide-react';
import { lazy, Suspense, type ComponentType, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router-dom';
import { LoyaltyCard } from '../../components/ui/LoyaltyCard';
import { useOnline } from '../../components/ui/useOnline';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { CardDetail } from './CardDetail';
import { CardList } from './CardList';
import type { CardView } from './cards';
import styles from './Cards.module.css';
import { ComingCards } from './ComingCards';

export interface CardsSource {
  load: () => Promise<CardView[]>;
  /** Bouton d'essai sous la première carte (démonstration). */
  Stamp?: ComponentType<{ card: CardView; onStamped: () => void }>;
}

// Aucune API de fidélité (BE-040 à BE-044) : exemples en développement et avec `build:demo`
// seulement. La condition est écrite ici pour que la production ne les embarque pas.
const DEMO: CardsSource | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? {
        load: () => import('../../demo/cards').then((m) => m.demoCards()),
        Stamp: lazy(() => import('../../demo/CardsDemo')),
      }
    : null;

function Cards({ source: { load, Stamp } }: { source: CardsSource }) {
  const { t } = useTranslation();
  const online = useOnline();
  const { cardId } = useParams();
  const client = useQueryClient();
  // `always` : la lecture est locale, elle doit aboutir sans réseau.
  const { data, isError, refetch } = useQuery({
    queryKey: ['loyalty-cards'],
    queryFn: load,
    networkMode: 'always',
  });

  const stamp = Stamp
    ? (card: CardView) => (
        <Suspense fallback={null}>
          <Stamp
            card={card}
            onStamped={() => void client.invalidateQueries({ queryKey: ['loyalty-cards'] })}
          />
        </Suspense>
      )
    : undefined;

  if (data && cardId !== undefined) {
    return <CardDetail card={data.find((card) => card.id === cardId)} />;
  }

  const content = () => {
    if (data) return <CardList cards={data} {...(stamp && { action: stamp })} />;
    if (!isError) return <LoyaltyCard loading />;
    if (!online) return <p role="status">{t('loyalty.offlineEmpty')}</p>;
    return <LoyaltyCard error={t('loyalty.error')} onRetry={() => void refetch()} />;
  };

  return <ListScreen offline={!online && Boolean(data)}>{content()}</ListScreen>;
}

function ListScreen({ offline, children }: { offline: boolean; children: ReactNode }) {
  const { t } = useTranslation();
  useDocumentTitle(t('loyalty.title'));
  return (
    <main className={styles.page}>
      <div className={styles.top}>
        <div>
          <h1 className={styles.heading}>{t('loyalty.title')}</h1>
          <p className={styles.muted}>{t('loyalty.subtitle')}</p>
        </div>
        <div className={styles.offline}>
          <CloudOff size={24} />
          <p role={offline ? 'status' : undefined}>
            {t(offline ? 'loyalty.offlineKept' : 'loyalty.offlineReady')}
          </p>
        </div>
      </div>
      {children}
    </main>
  );
}

export default function CardsPage({ source = DEMO }: { source?: CardsSource | null }) {
  return source ? <Cards source={source} /> : <ComingCards />;
}
