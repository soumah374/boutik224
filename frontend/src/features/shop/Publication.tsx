import { ArrowRight, CircleHelp, Eye, LogIn, QrCode, Upload } from 'lucide-react';
import { useEffect, useId, useRef, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { ApiError, messageFor, needsReconnect, waitText } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { DoubtNotice } from '../../components/ui/DoubtNotice';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { BRAND_NAME } from '../../config/brand';
import type { Doubt } from '../../lib/useDoubt';
import { ShareButton } from '../shop-public/ShareButton';
import styles from './Shop.module.css';
import type { Shop } from './shopApi';
import { missingFrom, refusedFor, type Requirement, type usePublish } from './usePublish';

const SCREENS: Record<Requirement, string> = {
  name: '/vitrine/modifier',
  trades: '/vitrine/modifier',
  quartier: '/vitrine/modifier',
  photo: '/vitrine/photos',
};

const REFUSALS: Record<string, string | undefined> = {
  shop_incomplete: 'shop.publish.errors.incomplete',
  invalid_transition: 'shop.publish.errors.transition',
};

function Card({ title, focus, children }: { title: string; focus?: boolean; children: ReactNode }) {
  const { t } = useTranslation();
  const heading = useRef<HTMLHeadingElement>(null);
  // Le bouton qui avait le focus disparaît avec la mise en ligne : la confirmation le reprend.
  useEffect(() => {
    if (focus) heading.current?.focus();
  }, [focus]);
  return (
    <section className={cx(panels.card, styles.publication)} aria-label={t('shop.publish.title')}>
      <h2 ref={heading} tabIndex={-1}>
        {title}
      </h2>
      {children}
    </section>
  );
}

interface Props {
  shop: Shop;
  notPro: boolean;
  publication: ReturnType<typeof usePublish>;
}

/** Là où l'écran renvoie à l'équipe : le chemin pour la joindre. */
function TeamContact() {
  const { t } = useTranslation();
  return (
    <ButtonLink variant="secondary" icon={CircleHelp} to="/aide#contact" state={{ topic: 'shop' }}>
      {t('help.link')}
    </ButtonLink>
  );
}

/** Avant la mise en ligne : ce qui manque, ce qui deviendra public, et le bouton. */
function Pending({ shop, notPro, publication }: Props) {
  const { t } = useTranslation();
  const blockedId = useId();
  const { publish, sending, error } = publication;
  const local = missingFrom(shop);
  const missing = [...new Set([...local, ...refusedFor(error)])];
  // Compte remis en client : il n'ajoute plus de photo, rien ne l'y envoie.
  const stuck = notPro && missing.includes('photo');
  const message = () => {
    if (error instanceof ApiError && error.code === 'rate_limited') {
      return t('shop.publish.errors.rateLimited', { wait: waitText(error.retryAfter) });
    }
    const key = error instanceof ApiError ? REFUSALS[error.code] : undefined;
    return key ? t(key) : messageFor(error);
  };

  return (
    <Card title={t('shop.publish.pendingTitle')}>
      <p>{t('shop.publish.onlyYou')}</p>
      {missing.length === 0 ? (
        <p>{t('shop.publish.ready')}</p>
      ) : (
        <>
          <p>{t('shop.publish.missing')}</p>
          <ul className={styles.missing}>
            {missing.map((item) => (
              <li key={item}>
                {item === 'photo' && stuck ? (
                  t('shop.publish.photoRefused', { brand: BRAND_NAME })
                ) : (
                  <Link to={SCREENS[item]}>
                    <span>{t(`shop.publish.requirements.${item}`)}</span>
                    <ArrowRight size={20} aria-hidden="true" />
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {stuck && <TeamContact />}
      <p className={panels.muted}>{t('shop.publish.public')}</p>
      <p className={panels.muted}>{t('shop.present.home')}</p>
      {error && <p role="alert">{message()}</p>}
      {/* Ce que la vitrine lue n'a pas encore ne part pas ; après un refus, le serveur tranche. */}
      <Button
        icon={needsReconnect(error) ? LogIn : Upload}
        disabled={local.length > 0}
        aria-describedby={local.length > 0 ? blockedId : undefined}
        loading={sending}
        loadingLabel={t('shop.publish.sending')}
        onClick={() => publish(shop.id)}
      >
        {t(needsReconnect(error) ? 'common.reconnect' : 'shop.publish.submit')}
      </Button>
      {local.length > 0 && <p id={blockedId}>{t('shop.publish.blocked')}</p>}
    </Card>
  );
}

/** L'état de la vitrine, dit simplement, et ce qu'il reste à faire. */
export function Publication({ shop, notPro, publication, doubt }: Props & { doubt: Doubt }) {
  const { t } = useTranslation();
  const status = shop.status ?? 'registered';

  // Rien de ce qui suit ne serait sûr, ni le bouton sans risque.
  if (doubt.about) {
    const title = doubt.about === 'publish' ? 'doubt.publishTitle' : 'doubt.title';
    return (
      <Card title={t(title)}>
        <DoubtNotice doubt={doubt} takeFocus={publication.error !== null} />
      </Card>
    );
  }

  if (status === 'registered' || status === 'phone_verified') {
    return <Pending shop={shop} notPro={notPro} publication={publication} />;
  }
  if (status === 'active') {
    // Ensuite, la fiche le dit elle-même et reste à la place que lui donne le modèle.
    if (!publication.published) return null;
    return (
      <Card title={t('shop.publish.onlineTitle')} focus>
        <p>{t('shop.publish.done')}</p>
        <div className={panels.actions}>
          <ButtonLink icon={Eye} to={`/shops/${shop.id}`}>
            {t('shop.publish.view')}
          </ButtonLink>
          <ShareButton id={shop.id} title={shop.name ?? t('publicShop.unnamed')} />
          <ButtonLink variant="secondary" icon={QrCode} to="/vitrine/qr">
            {t('shop.publish.qr')}
          </ButtonLink>
        </div>
      </Card>
    );
  }
  if (status !== 'suspended' && status !== 'closed') return null;
  return (
    <Card title={t(`shop.publish.${status}Title`)}>
      <p>{t(`shop.publish.${status}`, { brand: BRAND_NAME })}</p>
      {status === 'suspended' && <TeamContact />}
    </Card>
  );
}
