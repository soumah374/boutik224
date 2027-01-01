import { ExternalLink, Mail, Phone, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router-dom';
import button from '../../components/ui/Button.module.css';
import { cx } from '../../components/ui/cx';
import { BRAND_NAME } from '../../config/brand';
import { CONTACT, type ContactHours } from '../../config/contact';
import { formatPhone } from '../../lib/phone';
import styles from './Help.module.css';
import { CONTACT_ID, TOPICS } from './topics';

const SUBJECTS = [...TOPICS.map((topic) => topic.key), 'other'];

/** Lien qui quitte l'application : l'adresse de la page ne suit pas (`noreferrer`). */
function Outside({ href, label, icon: Icon }: { href: string; label: string; icon: LucideIcon }) {
  const web = href.startsWith('https:');
  return (
    <a
      className={cx(button.button, button.secondary, styles.outside)}
      href={href}
      {...(web && { target: '_blank', rel: 'noopener noreferrer' })}
    >
      <Icon size={22} />
      <span>{label}</span>
    </a>
  );
}

/**
 * Message prérempli fait de textes fixes seulement : rien de la personne, ni de l'adresse de la
 * page. La réponse d'où l'on vient choisit un sujet dans la liste, jamais le texte du message.
 */
function WhatsApp({ number, topic }: { number: string; topic: string | undefined }) {
  const { t } = useTranslation();
  const { key: visit } = useLocation();
  const asked = SUBJECTS.find((key) => key === topic);
  const [chosen, setChosen] = useState({ visit, key: asked ?? 'other' });
  // Chaque lien suivi depuis une réponse remet son sujet, même après un autre choix.
  if (asked && visit !== chosen.visit) setChosen({ visit, key: asked });
  const message = t('help.contact.message', { topic: t(`help.topics.${chosen.key}`) });
  const href = `https://wa.me/${number.replace('+', '')}?text=${encodeURIComponent(message)}`;

  return (
    <>
      <label className={styles.subject}>
        {t('help.contact.subject')}
        <select
          value={chosen.key}
          onChange={(event) => setChosen({ visit: chosen.visit, key: event.target.value })}
        >
          {SUBJECTS.map((key) => (
            <option key={key} value={key}>
              {t(`help.topics.${key}`)}
            </option>
          ))}
        </select>
      </label>
      <Outside href={href} label={t('help.contact.whatsapp')} icon={ExternalLink} />
      <p className={styles.value}>{formatPhone(number)}</p>
    </>
  );
}

function Hours({ hours }: { hours: ContactHours[] }) {
  const { t } = useTranslation();
  const days = ({ from, to }: ContactHours) => {
    const first = t(`shop.days.${from}`);
    if (from === to) return first;
    return t('help.contact.range', { from: first, to: t(`shop.days.${to}`).toLowerCase() });
  };
  return (
    <>
      <h3>{t('help.contact.hours')}</h3>
      <ul className={styles.hours}>
        {hours.map((slot) => (
          <li key={`${slot.from}-${slot.open}`}>
            {days(slot)} : {slot.open} – {slot.close}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Seules les coordonnées remplies dans `config/contact.ts` ont un bouton. */
export function Contact({ topic }: { topic: string | undefined }) {
  const { t } = useTranslation();
  const { whatsapp, phone, email, hours } = CONTACT;
  const reachable = Boolean(whatsapp || phone || email);

  return (
    <section className={styles.contact} id={CONTACT_ID} aria-labelledby="help-contact">
      <h2 id="help-contact" tabIndex={-1}>
        {t('help.contact.title')}
      </h2>
      {!reachable && <p>{t('help.contact.soon')}</p>}
      {reachable && (
        <>
          <p>{t('help.contact.outside', { brand: BRAND_NAME })}</p>
          {whatsapp && <WhatsApp number={whatsapp} topic={topic} />}
          {phone && (
            <>
              <Outside href={`tel:${phone}`} label={t('help.contact.call')} icon={Phone} />
              <p className={styles.value}>{formatPhone(phone)}</p>
            </>
          )}
          {email && (
            <>
              <Outside href={`mailto:${email}`} label={t('help.contact.email')} icon={Mail} />
              <p className={styles.value}>{email}</p>
            </>
          )}
          {hours.length > 0 && <Hours hours={hours} />}
          <p className={styles.reminder}>{t('help.contact.reminder')}</p>
        </>
      )}
    </section>
  );
}
