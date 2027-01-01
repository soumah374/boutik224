import { House, SearchX } from 'lucide-react';
import { lazy, Suspense, useEffect, useState, type ComponentType, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router-dom';
import { isNotFound, messageFor } from '../../api/errors';
import { EmptyState } from '../../components/ui/EmptyState';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { ContactBar } from './ContactBar';
import styles from './PublicShop.module.css';
import { parseShopId } from './publicShop';
import { SHOP_DEMO, ShopDetails, type DemoOptions } from './ShopDetails';
import { ShareButton } from './ShareButton';
import { useAudience } from './useAudience';
import { usePublicShop } from './usePublicShop';

/** Vitrine entièrement fictive de la maquette, adressée par `/shops/demo-<nom>`. */
type DemoShop = ComponentType<{ slug: string; notFound: ReactNode }>;

// La condition est écrite ici pour que la production n'embarque pas la vitrine d'exemple.
const DEMO_SHOP: DemoShop | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? lazy(() => import('../../demo/DemoShopPage'))
    : null;

/** Au-delà, on dit que le réseau est lent plutôt que de laisser un squelette muet. */
const SLOW_MS = 5000;

const savedAt = (at: number) => {
  const format = (options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat('fr-GN', { ...options, timeZone: 'Africa/Conakry' }).format(at);
  return {
    date: format({ day: 'numeric', month: 'long' }),
    time: format({ hour: '2-digit', minute: '2-digit' }),
  };
};

function NotFound() {
  const { t } = useTranslation();
  return (
    <main>
      <EmptyState
        icon={SearchX}
        headingLevel={1}
        title={t('publicShop.notFound')}
        text={t('publicShop.notFoundText')}
      />
      <Link className={styles.home} to="/">
        <House size={22} />
        {t('soon.home')}
      </Link>
    </main>
  );
}

function Loading() {
  const { t } = useTranslation();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <main>
      <Skeleton lines={5} label={t('shop.loading')} />
      {slow && <p>{t('publicShop.slow')}</p>}
    </main>
  );
}

function Shop({ id, demo, fictitious }: { id: number } & DemoOptions) {
  const { t } = useTranslation();
  const online = useOnline();
  const query = usePublicShop(id);
  const { data, error, isError, refetch } = query;
  // La démonstration ne signale rien ; une copie du téléphone non plus.
  const reportContact = useAudience(id, {
    enabled: !fictitious,
    fromServer: data !== undefined && query.isFetchedAfterMount && !isError,
  });

  // Une vitrine retirée n'est plus montrée, même si une copie était à l'écran.
  if (isNotFound(error)) return <NotFound />;
  if (!data) {
    if (!online) {
      return (
        <main>
          <p role="status">{t('publicShop.offline')}</p>
        </main>
      );
    }
    if (!isError) return <Loading />;
    return (
      <main>
        <p role="alert">{messageFor(error)}</p>
        <RetryButton error={error} onRetry={() => void refetch()} />
      </main>
    );
  }
  const stale = !online || isError || !query.isFetchedAfterMount;
  return (
    <main className={styles.page}>
      {stale && (
        <div className={styles.stale}>
          <p>{t('publicShop.savedCopy', savedAt(query.dataUpdatedAt))}</p>
          {isError && online && (
            <>
              <p role="alert">{messageFor(error)}</p>
              <RetryButton error={error} onRetry={() => void refetch()} />
            </>
          )}
        </div>
      )}
      <ShopDetails
        shop={data}
        demo={demo}
        fictitious={fictitious}
        failed={isError}
        action={<ShareButton id={data.id} title={data.name ?? t('publicShop.unnamed')} />}
        bar={
          <ContactBar
            {...(data.phone && { phone: data.phone })}
            {...(data.whatsapp && { whatsapp: data.whatsapp })}
            fictitious={fictitious}
            onContact={reportContact}
          />
        }
      />
    </main>
  );
}

export default function PublicShopPage({
  demo = SHOP_DEMO,
  demoShop: DemoPage = DEMO_SHOP,
  // La version de démonstration ne fait appeler personne ; en développement, on appelle le
  // backend local.
  fictitious = import.meta.env.MODE === 'demo',
}: Partial<DemoOptions & { demoShop: DemoShop | null }>) {
  const { shopId } = useParams();
  const slug = /^demo-([a-z]+)$/.exec(shopId ?? '')?.[1];
  if (slug && DemoPage) {
    return (
      <Suspense fallback={<Loading />}>
        <DemoPage slug={slug} notFound={<NotFound />} />
      </Suspense>
    );
  }
  const id = parseShopId(shopId);
  return id === undefined ? (
    <NotFound />
  ) : (
    <Shop key={id} id={id} demo={demo} fictitious={fictitious} />
  );
}
