import { useQuery } from '@tanstack/react-query';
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
  /** Avertissement affiché avec les cartes (démonstration). */
  Notice?: ComponentType;
}

// Aucune API de fidélité (BE-040 à BE-044) : exemples en développement et avec `build:demo`
// seulement. La condition est écrite ici pour que la production ne les embarque pas.
const DEMO: CardsSource | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? {
        load: () => import('../../demo/cards').then((m) => m.demoCards),
        Notice: lazy(() => import('../../demo/CardsDemo')),
      }
    : null;

function Cards({ source: { load, Notice } }: { source: CardsSource }) {
  const { t } = useTranslation();
  const online = useOnline();
  const { cardId } = useParams();
  // `always` : la lecture est locale, elle doit aboutir sans réseau.
  const { data, isError, refetch } = useQuery({
    queryKey: ['loyalty-cards'],
    queryFn: load,
    networkMode: 'always',
  });

  const notice = Notice && (
    <Suspense fallback={null}>
      <Notice />
    </Suspense>
  );

  if (data && cardId !== undefined) {
    return <CardDetail card={data.find((card) => card.id === cardId)} notice={notice} />;
  }

  const content = () => {
    if (data) return <CardList cards={data} />;
    if (!isError) return <LoyaltyCard loading />;
    if (!online) return <p role="status">{t('loyalty.offlineEmpty')}</p>;
    return <LoyaltyCard error={t('loyalty.error')} onRetry={() => void refetch()} />;
  };

  return (
    <ListScreen>
      {notice}
      {data && !online && (
        <p role="status" className={styles.offline}>
          {t('loyalty.offlineKept')}
        </p>
      )}
      {content()}
    </ListScreen>
  );
}

function ListScreen({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  useDocumentTitle(t('loyalty.title'));
  return (
    <main className={styles.page}>
      <h1 className={styles.heading}>{t('loyalty.title')}</h1>
      {children}
    </main>
  );
}

export default function CardsPage({ source = DEMO }: { source?: CardsSource | null }) {
  return source ? <Cards source={source} /> : <ComingCards />;
}
