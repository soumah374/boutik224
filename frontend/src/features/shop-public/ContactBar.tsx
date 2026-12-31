import { MessageCircle, Phone, type LucideIcon } from 'lucide-react';
import { useContext, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { ContactSlotContext } from '../../components/layout/contactSlot';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import styles from './PublicShop.module.css';

interface Contact {
  href: string;
  label: string;
  icon: LucideIcon;
  external?: boolean;
  kind: ContactKind;
}

export type ContactKind = 'call' | 'whatsapp';

/**
 * « Appeler » et « WhatsApp », rangés avec la navigation basse : toujours visibles, sans rien
 * recouvrir. Un numéro absent ne laisse pas de bouton. Une seule action principale.
 * `fictitious` (démonstration) : aucun lien vers un vrai numéro, et on le dit à l'appui.
 * `onContact` est prévenu à l'appui d'un vrai lien, sans le retenir.
 */
export function ContactBar({
  phone,
  whatsapp,
  fictitious,
  onContact,
}: {
  phone?: string;
  whatsapp?: string;
  fictitious: boolean;
  onContact?: (kind: ContactKind) => void;
}) {
  const { t } = useTranslation();
  const slot = useContext(ContactSlotContext);
  const [told, setTold] = useState(false);
  if ((!phone && !whatsapp) || slot === null) return null;

  const contacts: Contact[] = [
    ...(phone
      ? [{ kind: 'call' as const, href: `tel:${phone}`, label: t('publicShop.call'), icon: Phone }]
      : []),
    ...(whatsapp
      ? [
          {
            kind: 'whatsapp' as const,
            href: whatsapp,
            label: 'WhatsApp',
            icon: MessageCircle,
            external: true,
          },
        ]
      : []),
  ];
  const bar = (
    <section className={styles.contact} aria-label={t('publicShop.contact')} data-contact-bar>
      {contacts.map(({ kind, href, label, icon: Icon, external }, index) => {
        const primary = index === 0;
        const look = {
          'data-primary': primary,
          className: cx(button.button, primary ? button.primary : button.secondary, styles.action),
        };
        const content = (
          <>
            <Icon size={20} />
            <span>{label}</span>
          </>
        );
        return fictitious ? (
          <button key={label} type="button" onClick={() => setTold(true)} {...look}>
            {content}
          </button>
        ) : (
          <a
            key={label}
            href={href}
            onClick={() => onContact?.(kind)}
            {...(external && { target: '_blank', rel: 'noopener noreferrer' })}
            {...look}
          >
            {content}
          </a>
        );
      })}
      {fictitious && (
        <p role="status" className={styles.told}>
          {told ? t('publicShop.fictitious') : ''}
        </p>
      )}
    </section>
  );
  // Hors de la coquille (composant isolé), la barre suit le contenu.
  return slot ? createPortal(bar, slot) : bar;
}
