import { ArrowLeft } from 'lucide-react';
import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/Button';
import { PhotoSlot } from './PhotoSlot';
import styles from './PublicShop.module.css';

/** Revient à l'écran précédent ; arrivé par un lien direct, mène à l'accueil. */
function Back() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { key } = useLocation();
  return (
    <Button
      variant="quiet"
      className={styles.back}
      icon={ArrowLeft}
      onClick={() => void (key === 'default' ? navigate('/') : navigate(-1))}
    >
      {t('publicShop.back')}
    </Button>
  );
}

/** La fiche d'une vitrine : retour, couverture ou motif, puis les informations. */
export function ShopLayout({
  trade,
  action,
  media,
  children,
}: {
  trade?: string | undefined;
  /** La couverture ; sans elle, le motif au pictogramme du métier. */
  media?: ReactNode;
  /** Action secondaire, face au retour (« Partager »). */
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <>
      <div className={styles.top}>
        <Back />
        {action}
      </div>
      <div className={styles.profile}>
        {media ?? <PhotoSlot trade={trade} />}
        <div className={styles.details}>{children}</div>
      </div>
    </>
  );
}
