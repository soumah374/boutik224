import { Camera, ImagePlus, Images, MessageCircle, QrCode } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor } from '../../api/errors';
import button from '../../components/ui/Button.module.css';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import styles from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useOnline } from '../../components/ui/useOnline';
import { useDoubt } from '../../lib/useDoubt';
import { OwnerBar } from '../shop-public/OwnerBar';
import fiche from '../shop-public/PublicShop.module.css';
import { parseShop } from '../shop-public/publicShop';
import { ShareButton } from '../shop-public/ShareButton';
import { SHOP_DEMO, ShopDetails } from '../shop-public/ShopDetails';
import { DAYS, hoursFromApi } from './hours';
import { NoShop } from './NoShop';
import { NotProNotice, useNotPro } from './NotProNotice';
import { Publication } from './Publication';
import shop from './Shop.module.css';
import { MY_SHOP_KEY, useMyShop, type Shop } from './shopApi';
import { usePublish } from './usePublish';

/** Seuls les liens WhatsApp de wa.me sont affichés : on ne suit jamais une autre URL. */
const WHATSAPP_URL = /^https:\/\/wa\.me\/\d+$/;

function Skeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-label={label} aria-busy="true">
      <div className="skeleton" />
      <div className="skeleton" />
    </div>
  );
}

/** Ce que « vous avez déjà une vitrine » doit ajouter quand le public ne la voit pas. */
const UNSEEN: Record<string, string | undefined> = {
  registered: 'shop.notice.notYetOnline',
  phone_verified: 'shop.notice.notYetOnline',
  suspended: 'shop.notice.notVisible',
  closed: 'shop.notice.notVisible',
};

/** Ce qui manque à la fiche, dit au propriétaire seul. */
function useMissing(mine: Shop, phone: string | undefined) {
  const { t } = useTranslation();
  const empty = {
    trades: mine.trades.length === 0,
    description: !mine.description,
    place: !mine.quartier,
    phone: !phone,
    hours: DAYS.every((day) => hoursFromApi(mine.opening_hours)[day].length === 0),
  };
  const fields = Object.entries(empty).filter(([, missing]) => missing);
  return fields.map(([key]) => t(`shop.fields.${key}`).toLowerCase()).join(', ');
}

/** La fiche que voit le public, avec le statut et les actions du propriétaire. */
function MyShop({ mine }: { mine: Shop }) {
  const { t } = useTranslation();
  const shown = parseShop(mine);
  const missing = useMissing(mine, shown?.phone);
  const notPro = useNotPro();
  const publication = usePublish();
  const doubt = useDoubt(MY_SHOP_KEY);
  // En doute, rien de ce qui découle de l'état n'est dit ni proposé.
  const current = doubt.about ? undefined : (mine.status ?? 'registered');
  const active = current === 'active';
  const statusLabel = current
    ? t(`shop.status.${current}`, { defaultValue: '' })
    : t('doubt.title');
  const whatsapp = mine.whatsapp_url && WHATSAPP_URL.test(mine.whatsapp_url) && mine.whatsapp_url;
  if (!shown) return <p role="alert">{t('publicShop.notFound')}</p>;
  return (
    <>
      <Publication shop={mine} notPro={notPro} publication={publication} doubt={doubt} />
      <ShopDetails
        shop={shown}
        demo={SHOP_DEMO}
        fictitious={false}
        action={
          active &&
          !publication.published && (
            <ShareButton id={mine.id} title={mine.name ?? t('publicShop.unnamed')} />
          )
        }
        status={statusLabel ? <p className={shop.status}>{statusLabel}</p> : null}
        showOpen={current !== undefined && current !== 'closed' && current !== 'suspended'}
        note={
          <>
            {notPro && current && (
              <NotProNotice status={current} hasPhoto={mine.photos.length > 0} />
            )}
            {whatsapp && (
              <a
                className={cx(button.button, button.secondary, fiche.route)}
                href={whatsapp}
                target="_blank"
                rel="noopener noreferrer"
              >
                <MessageCircle size={22} />
                <span>{t('shop.whatsappLink')}</span>
              </a>
            )}
            <ButtonLink
              className={fiche.route}
              variant="secondary"
              icon={Camera}
              to="/vitrine/photos"
            >
              {t('shop.myPhotos')}
            </ButtonLink>
            {current !== 'closed' && (
              <ButtonLink
                className={fiche.route}
                variant="secondary"
                icon={QrCode}
                to="/vitrine/qr"
              >
                {t('shop.myQr')}
              </ButtonLink>
            )}
            <ButtonLink
              className={fiche.route}
              variant="secondary"
              icon={Images}
              to="/vitrine/realisations"
            >
              {t('realizations.manage')}
            </ButtonLink>
            {(missing || (active && !publication.published)) && (
              <div className={fiche.help}>
                {active && !publication.published && <p>{t('shop.publish.online')}</p>}
                {missing && <p>{t('shop.missing', { fields: missing })}</p>}
              </div>
            )}
          </>
        }
        bar={<OwnerBar id={mine.id} status={current} />}
      />
    </>
  );
}

/**
 * Un lecteur d'écran n'annonce que ce qui change dans une zone déjà en place : le texte y arrive
 * après elle.
 */
function Announced({ text }: { text: string }) {
  const [shown, setShown] = useState('');
  useEffect(() => setShown(text), [text]);
  return <p role="status">{shown}</p>;
}

export default function ShopPage() {
  const { t } = useTranslation();
  const mine = useMyShop();
  const online = useOnline();
  const notice = (useLocation().state as { notice?: string } | null)?.notice;

  // Hors ligne, la requête attend : un squelette ne finirait jamais.
  if (mine.data === undefined && !online) {
    return (
      <main className={styles.page}>
        <p role="status">{t('common.needsNetwork')}</p>
      </main>
    );
  }
  if (mine.isPending) {
    return (
      <main className={styles.page}>
        <Skeleton label={t('shop.loading')} />
      </main>
    );
  }
  const forbidden = mine.error instanceof ApiError && mine.error.status === 403;
  // Une relecture manquée ne chasse pas la vitrine déjà lue : c'est l'écran qui dit ce qui est sûr.
  if (mine.isError && (forbidden || mine.data === undefined)) {
    return (
      <main className={styles.page}>
        <p role="alert">{forbidden ? t('shop.notProfessional') : messageFor(mine.error)}</p>
        {!forbidden && <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />}
      </main>
    );
  }
  if (mine.data === null) {
    return (
      <main className={cx(styles.page, styles.narrow)}>
        <NoShop titled />
      </main>
    );
  }
  // Une fois en ligne, les bandeaux d'après création ne sont plus vrais.
  const outdated =
    mine.data.status === 'active' && (notice === 'created' || notice === 'becamePro');
  // Les autres bandeaux le disent déjà.
  const unseen = notice === 'exists' ? UNSEEN[mine.data.status ?? 'registered'] : undefined;
  return (
    <main className={fiche.page}>
      {notice && !outdated && (
        <div className={shop.notice}>
          <Announced text={t(`shop.notice.${notice}`)} />
          {unseen && <Announced text={t(unseen)} />}
          {notice === 'becamePro' && (
            <>
              <p>{t('shop.notice.next')}</p>
              <ButtonLink icon={ImagePlus} to="/vitrine/photos">
                {t('shop.notice.addPhoto')}
              </ButtonLink>
            </>
          )}
        </div>
      )}
      <MyShop mine={mine.data} />
    </main>
  );
}
