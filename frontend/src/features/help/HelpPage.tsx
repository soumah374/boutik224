import { ShieldCheck, Store, UserRound, MessageCircle, type LucideIcon } from 'lucide-react';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { Contact } from './Contact';
import styles from './Help.module.css';
import { CONTACT_ID, TOPICS, type Question } from './topics';
import { useAnchor } from './useAnchor';

const ACTIONS: Record<NonNullable<Question['action']>, { to: string; icon: LucideIcon }> = {
  profile: { to: '/profil', icon: UserRound },
  shop: { to: '/vitrine', icon: Store },
  contact: { to: `/aide#${CONTACT_ID}`, icon: MessageCircle },
};

/** `<details>` natif : clavier et lecteur d'écran sans rien ajouter. */
function Answer({ id, action }: Question) {
  const { t } = useTranslation();
  const question = t(`help.questions.${id}.q`);
  const paragraphs = t(`help.questions.${id}.a`, { returnObjects: true }) as string[];
  const go = action && ACTIONS[action];
  return (
    <details id={id} className={styles.question}>
      <summary>{question}</summary>
      <div className={styles.answer}>
        {paragraphs.map((text) => (
          <p key={text}>{text}</p>
        ))}
        {go && (
          <Link className={styles.link} to={go.to}>
            <go.icon size={22} />
            {t(`help.actions.${action}`)}
          </Link>
        )}
        <Link
          className={styles.permalink}
          to={`/aide#${id}`}
          aria-label={t('help.permalinkOf', { question })}
        >
          {t('help.permalink')}
        </Link>
      </div>
    </details>
  );
}

/** Aide et contact : textes seuls, aucun appel d'API, lisible hors ligne. */
export default function HelpPage() {
  const { t } = useTranslation();
  const { hash } = useLocation();
  const page = useRef<HTMLElement>(null);
  useDocumentTitle(t('help.title'));
  useAnchor(page);
  const subjects = [
    ...TOPICS.map(({ id, key }) => ({ id, label: t(`help.topics.${key}`) })),
    { id: CONTACT_ID, label: t('help.contact.title') },
  ];

  return (
    <main ref={page} className={styles.help}>
      <h1 tabIndex={-1}>{t('help.title')}</h1>
      <div className={styles.warning} role="note">
        <ShieldCheck size={24} />
        <p>{t('help.warning')}</p>
      </div>
      <nav aria-label={t('help.summary')}>
        <ul className={styles.summary}>
          {subjects.map(({ id, label }) => (
            <li key={id}>
              <Link to={`/aide#${id}`}>{label}</Link>
            </li>
          ))}
        </ul>
      </nav>
      {TOPICS.map(({ id, key, questions }) => (
        <section key={id} id={id} className={styles.topic} aria-labelledby={`help-${key}`}>
          <h2 id={`help-${key}`} tabIndex={-1}>
            {t(`help.topics.${key}`)}
          </h2>
          {questions.map((question) => (
            <Answer key={question.id} {...question} />
          ))}
        </section>
      ))}
      <Contact anchor={hash.slice(1)} />
    </main>
  );
}
