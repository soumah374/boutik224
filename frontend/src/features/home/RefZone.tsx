import type { UseQueryResult } from '@tanstack/react-query';
import { useEffect, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import styles from './Home.module.css';

interface Props<T> {
  zone: 'communes' | 'trades';
  query: UseQueryResult<T[]>;
  children: (data: T[]) => ReactNode;
}

/** Une zone reliée à l'API : chargement, vide, erreur, hors ligne avec ou sans données. */
export function RefZone<T>({ zone, query, children }: Props<T>) {
  const { t } = useTranslation();
  const online = useOnline();
  const { data, isError, refetch } = query;

  // Au retour du réseau, ce qui manque est redemandé sans que la personne ait à toucher.
  const wasOnline = useRef(online);
  useEffect(() => {
    if (online && !wasOnline.current && data === undefined) void refetch();
    wasOnline.current = online;
  }, [online, data, refetch]);

  if (data) {
    if (data.length === 0) return <p>{t(`home.${zone}Empty`)}</p>;
    return (
      <>
        {children(data)}
        {!online && <p className={styles.note}>{t('home.cached')}</p>}
      </>
    );
  }
  if (!online) return <p role="status">{t(`home.${zone}Offline`)}</p>;
  if (isError) {
    return (
      <div>
        <p role="alert">{messageFor(query.error)}</p>
        <RetryButton error={query.error} onRetry={() => void refetch()} />
      </div>
    );
  }
  return <Skeleton lines={3} label={t(`home.${zone}Loading`)} />;
}
