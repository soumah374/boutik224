import { Eye, Pencil } from 'lucide-react';
import { useContext } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { ContactSlotContext } from '../../components/layout/contactSlot';
import { ButtonLink } from '../../components/ui/ButtonLink';
import styles from './PublicShop.module.css';

/** La barre du modèle, pour le propriétaire : gérer sa vitrine plutôt que s'appeler. */
export function OwnerBar({ id, status }: { id: number; status: string | undefined }) {
  const { t } = useTranslation();
  const slot = useContext(ContactSlotContext);
  if (slot === null || status === 'closed') return null;
  const bar = (
    <section className={styles.contact} aria-label={t('shop.manage')} data-contact-bar>
      <ButtonLink
        className={styles.action}
        icon={Pencil}
        to="/vitrine/modifier"
        aria-label={t('shop.edit')}
      >
        {t('shop.editShort')}
      </ButtonLink>
      {status === 'active' && (
        <ButtonLink className={styles.action} variant="secondary" icon={Eye} to={`/shops/${id}`}>
          {t('shop.publicLink')}
        </ButtonLink>
      )}
    </section>
  );
  return slot ? createPortal(bar, slot) : bar;
}
