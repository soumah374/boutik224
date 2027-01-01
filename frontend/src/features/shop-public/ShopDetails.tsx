import { MapPin, Navigation } from 'lucide-react';
import { lazy, Suspense, useEffect, type ComponentType, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { Skeleton } from '../../components/ui/Skeleton';
import { useOnline } from '../../components/ui/useOnline';
import { BRAND_NAME } from '../../config/brand';
import { formatPhone } from '../../lib/phone';
import { TradeIcon } from '../home/tradeIcons';
import { useTrades } from '../shop/referentialsApi';
import styles from './PublicShop.module.css';
import { directionsUrl, type PublicShop } from './publicShop';
import { Realizations } from './Realizations';
import { ShopStatus, ShopWeek } from './ShopHours';
import { ShopLayout } from './ShopLayout';
import { ShopPhotos } from './ShopPhotos';

/** Morceau d'exemple d'une vitrine de l'API : ce qu'elle ne fournit pas encore. */
type DemoPart = ComponentType<{ part: 'profile' | 'sections' }>;
// Avis et badges n'ont pas d'API : exemples en développement et avec `build:demo`
// seulement. La condition est écrite ici pour que la production ne les embarque pas.
export const SHOP_DEMO: DemoPart | null =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? lazy(() => import('../../demo/ShopDemo'))
    : null;

/**
 * Le nom donné par la vitrine, sinon celui du référentiel (copie ancienne). Un code sans nom
 * connu n'est montré qu'au propriétaire.
 */
function Trades({ shop, keepUnknown }: { shop: PublicShop; keepUnknown: boolean }) {
  const { t } = useTranslation();
  const trades = useTrades().data;
  const known = shop.trades.flatMap((code) => {
    const byCode = (item: { code: string }) => item.code === code;
    const trade = shop.tradeDetails?.find(byCode) ?? trades?.find(byCode);
    return trade ?? (trades && keepUnknown ? { code, name: code } : []);
  });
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

export interface DemoOptions {
  demo: DemoPart | null;
  /** Démonstration : numéro au format fictif, aucun lien d'appel. */
  fictitious: boolean;
}

interface Props extends DemoOptions {
  shop: PublicShop;
  /** Face au retour. */
  action?: ReactNode;
  /** Sous le nom : le statut. Seul le propriétaire en a un. */
  status?: ReactNode;
  /** Faux quand la vitrine ne reçoit personne (fermée, suspendue). */
  showOpen?: boolean;
  /** Encart en bas de la fiche. */
  note?: ReactNode;
  /** Actions collées en bas de l'écran. */
  bar: ReactNode;
  /** La lecture a échoué : aucune photo n'est plus attendue. */
  failed?: boolean;
}

/** La fiche d'une vitrine de l'API et ses sections, pour le public comme pour son propriétaire. */
export function ShopDetails({
  shop,
  demo: Demo,
  fictitious,
  action,
  status,
  showOpen = true,
  note,
  bar,
  failed = false,
}: Props) {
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
      <ShopPhotos
        photos={shop.photos ?? []}
        // Copie du téléphone en attendant la réponse : la place des photos est gardée.
        awaited={online && !failed && !shop.photos ? (shop.photoCount ?? 0) : 0}
        name={name}
        trade={shop.trades[0]}
      >
        {(media, others) => (
          <>
            <ShopLayout trade={shop.trades[0]} action={action} media={media}>
              <Trades shop={shop} keepUnknown={status !== undefined} />
              <h1 className={styles.name}>{name}</h1>
              {Demo && (
                <Suspense fallback={<Skeleton lines={2} />}>
                  <Demo part="profile" />
                </Suspense>
              )}
              {status}
              {shop.description && (
                <p className={styles.description} data-description>
                  {shop.description}
                </p>
              )}
              {showOpen && <ShopStatus hours={shop.hours} />}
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
              {note}
            </ShopLayout>
            {others}
          </>
        )}
      </ShopPhotos>
      <Realizations shopId={shop.id} trade={shop.trades[0]} asOwner={status !== undefined} />
      {Demo && (
        <Suspense fallback={<Skeleton lines={3} />}>
          <Demo part="sections" />
        </Suspense>
      )}
      {bar}
    </>
  );
}
