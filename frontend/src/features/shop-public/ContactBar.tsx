import { MessageCircle, Phone } from 'lucide-react';
import { useContext } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { ContactSlotContext } from '../../components/layout/contactSlot';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import styles from './PublicShop.module.css';

/**
 * « Appeler » et « WhatsApp », rangés avec la navigation basse : toujours visibles, sans rien
 * recouvrir. Un numéro absent ne laisse pas de bouton. Une seule action principale.
 */
export function ContactBar({ phone, whatsapp }: { phone?: string; whatsapp?: string }) {
  const { t } = useTranslation();
  const slot = useContext(ContactSlotContext);
  if ((!phone && !whatsapp) || slot === null) return null;

  const look = (primary: boolean) => ({
    'data-primary': primary,
    className: cx(button.button, primary ? button.primary : button.secondary, styles.action),
  });
  const bar = (
    <section className={styles.contact} aria-label={t('publicShop.contact')} data-contact-bar>
      {phone && (
        <a href={`tel:${phone}`} {...look(true)}>
          <Phone size={22} />
          <span>{t('publicShop.call')}</span>
        </a>
      )}
      {whatsapp && (
        <a href={whatsapp} target="_blank" rel="noopener noreferrer" {...look(!phone)}>
          <MessageCircle size={22} />
          <span>WhatsApp</span>
        </a>
      )}
    </section>
  );
  // Hors de la coquille (composant isolé), la barre suit le contenu.
  return slot ? createPortal(bar, slot) : bar;
}
