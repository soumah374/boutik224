import { House, MapPin, Navigation, SearchX } from 'lucide-react';
import { lazy, Suspense, useEffect, useState, type ComponentType, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router-dom';
import { isNotFound, messageFor } from '../../api/errors';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { EmptyState } from '../../components/ui/EmptyState';
import { RetryButton } from '../../components/ui/RetryButton';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { BRAND_NAME } from '../../config/brand';
import { useTrades } from '../shop/referentialsApi';
import { TradeIcon } from '../home/tradeIcons';
import { ContactBar } from './ContactBar';
import { ShopLayout } from './ShopLayout';
import styles from './PublicShop.module.css';
import { formatPhone } from '../../lib/phone';
import { directionsUrl, parseShopId, type PublicShop } from './publicShop';
import { ShareButton } from './ShareButton';
import { ShopStatus, ShopWeek } from './ShopHours';
import { usePublicShop } from './usePublicShop';

/** Morceau d'exemple d'une vitrine de l'API : ce qu'elle ne fournit pas encore. */
type DemoPart = ComponentType<{ part: 'profile' | 'sections' }>;
/** Vitrine entièrement fictive de la maquette, adressée par `/shops/demo-<nom>`. */
type DemoShop = ComponentType<{ slug: string; notFound: ReactNode }>;

// Réalisations, avis et badges n'ont pas d'API : exemples en développement et avec `build:demo`
// seulement. La condition est écrite ici pour que la production ne les embarque pas.
const DEMO: DemoPart | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? lazy(() => import('../../demo/ShopDemo'))
    : null;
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

/** Les noms viennent du référentiel ; un code sans nom connu n'est pas montré. */
function Trades({ codes }: { codes: string[] }) {
  const { t } = useTranslation();
  const trades = useTrades().data ?? [];
  const known = codes.flatMap((code) => trades.filter((trade) => trade.code === code));
  if (known.length === 0) return null;
  return (
    <ul className={styles.trades} aria-label={t('shop.fields.trades')}>
      {known.map(({ code, name }) => (
        <li key={code}>
          <TradeIcon code={code} size={18} />
          {name}
        </li>
      ))}
    </ul>
  );
}

interface Options {
  demo: DemoPart | null;
  /** Démonstration : numéro au format fictif, aucun lien d'appel. */
  fictitious: boolean;
}

function Details({ shop, demo: Demo, fictitious }: { shop: PublicShop } & Options) {
  const { t } = useTranslation();
  const online = useOnline();
  const name = shop.name ?? t('publicShop.unnamed');
  const place = [shop.quartier, shop.commune].filter(Boolean).join(', ');

  useEffect(() => {
    document.title = `${name} – ${BRAND_NAME}`;
    return () => {
      document.title = BRAND_NAME;
    };
  }, [name]);

  return (
    <>
      <ShopLayout trade={shop.trades[0]} action={<ShareButton id={shop.id} title={name} />}>
        <Trades codes={shop.trades} />
        <h1 className={styles.name}>{name}</h1>
        {Demo && (
          <Suspense fallback={<Skeleton lines={2} />}>
            <Demo part="profile" />
          </Suspense>
        )}
        <ShopStatus hours={shop.hours} />
        {place && (
          <p className={styles.line}>
            <MapPin size={20} />
            <span>{place}</span>
          </p>
        )}
        {shop.phone && (
          <p className={styles.phone}>
            {fictitious ? t('publicShop.fictitiousPhone') : formatPhone(shop.phone)}
          </p>
        )}
        {!shop.phone && !shop.whatsapp && <p>{t('publicShop.noContact')}</p>}
        <ShopWeek hours={shop.hours} />
        {/* L'itinéraire ouvre un service en ligne : sans réseau, il ne mènerait à rien. */}
        {shop.location && online && (
          <section className={styles.position} aria-labelledby="shop-route">
            <h2 id="shop-route">{t('publicShop.position')}</h2>
            <p className={styles.note}>{t('publicShop.positionNote')}</p>
            <a
              className={cx(button.button, button.secondary, styles.route)}
              href={directionsUrl(shop.location)}
              target="_blank"
              rel="noopener noreferrer"
            >
              <Navigation size={22} />
              <span>{t('publicShop.directions')}</span>
            </a>
          </section>
        )}
      </ShopLayout>
      {Demo && (
        <Suspense fallback={<Skeleton lines={3} />}>
          <Demo part="sections" />
        </Suspense>
      )}
      <ContactBar
        {...(shop.phone && { phone: shop.phone })}
        {...(shop.whatsapp && { whatsapp: shop.whatsapp })}
        fictitious={fictitious}
      />
    </>
  );
}

function Shop({ id, demo, fictitious }: { id: number } & Options) {
  const { t } = useTranslation();
  const online = useOnline();
  const query = usePublicShop(id);
  const { data, error, isError, refetch } = query;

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
      <Details shop={data} demo={demo} fictitious={fictitious} />
    </main>
  );
}

export default function PublicShopPage({
  demo = DEMO,
  demoShop: DemoPage = DEMO_SHOP,
  // La version de démonstration ne fait appeler personne ; en développement, on appelle le
  // backend local.
  fictitious = import.meta.env.MODE === 'demo',
}: Partial<Options & { demoShop: DemoShop | null }>) {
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
