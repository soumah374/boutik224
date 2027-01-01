import {
  ArrowLeft,
  MessageCircle,
  Plus,
  ShieldCheck,
  Store,
  UserRound,
  type LucideIcon,
} from 'lucide-react';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import { LegalLinks } from '../../components/layout/LegalLinks';
import { useServices } from '../../app/ServicesContext';
import type { LoginResume } from '../auth/loginResume';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { Contact } from './Contact';
import styles from './Help.module.css';
import './helpTexts';
import { CONTACT_ID, TOPICS, topicOf, type Action, type Question } from './topics';
import { useAnchor } from './useAnchor';

const ACTIONS: Record<Action, { to: string; icon: LucideIcon }> = {
  profile: { to: '/profil', icon: UserRound },
  shop: { to: '/vitrine', icon: Store },
  present: { to: '/vitrine/nouvelle', icon: Plus },
  contact: { to: `/aide#${CONTACT_ID}`, icon: MessageCircle },
};

/** Seulement pour qui vient de la connexion ; la page demandée avant elle est gardée. */
function BackToLogin({ resume }: { resume: LoginResume }) {
  const { t } = useTranslation();
  return (
    <Link className={styles.link} to="/connexion" replace state={{ from: resume.from }}>
      <ArrowLeft size={22} />
      {t('help.back')}
    </Link>
  );
}

/** Les réponses citent les boutons de l'écran que la personne va retrouver. */
const VARIANTS = { sms: 'aSms', team: 'aTeam' } as const;

/** `<details>` natif : clavier et lecteur d'écran sans rien ajouter. */
function Answer({
  id,
  actions = [],
  topic,
  resume,
}: Question & { topic: string; resume: LoginResume | undefined }) {
  const { t } = useTranslation();
  const question = t(`help.questions.${id}.q`);
  const variant = resume?.path ? VARIANTS[resume.path] : 'a';
  const paragraphs = t([`help.questions.${id}.${variant}`, `help.questions.${id}.a`], {
    returnObjects: true,
  }) as string[];
  return (
    <details id={id} className={styles.question}>
      <summary>{question}</summary>
      <div className={styles.answer}>
        {paragraphs.map((text) => (
          <p key={text}>{text}</p>
        ))}
        {resume && topic === 'login' && <BackToLogin resume={resume} />}
        {actions.map((action) => {
          const { to, icon: Icon } = ACTIONS[action];
          return (
            <Link
              key={action}
              className={styles.link}
              to={to}
              // Le sujet du message à l'équipe : celui de cette réponse.
              {...(action === 'contact' && { state: { topic } })}
            >
              <Icon size={22} />
              {t(`help.actions.${action}`)}
            </Link>
          );
        })}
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
  const { hash, state } = useLocation();
  const resume = useServices().loginResume.read();
  const asked = (state as { topic?: string } | null)?.topic;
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
      {resume && <BackToLogin resume={resume} />}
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
            <Answer key={question.id} {...question} topic={key} resume={resume} />
          ))}
        </section>
      ))}
      <Contact topic={asked ?? topicOf(hash.slice(1))?.key} />
      <LegalLinks className={styles.legal} />
    </main>
  );
}
