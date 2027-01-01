import { ArrowLeft, TriangleAlert } from 'lucide-react';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { useDocumentTitle } from '../../lib/useDocumentTitle';
import { useAnchor } from '../help/useAnchor';
import styles from './Legal.module.css';
import { LegalSections, TEXTS, VersionLine, type TextKey } from './LegalDocument';
import { isValidated } from './legalState';

const OTHER = {
  terms: { to: '/confidentialite', label: 'legal.privacyFull' },
  privacy: { to: '/conditions', label: 'legal.terms' },
} as const;

/** Conditions ou confidentialité : textes seuls, aucun appel d'API, lisibles hors ligne. */
export default function LegalPage({ document }: { document: TextKey }) {
  const { t } = useTranslation();
  const page = useRef<HTMLElement>(null);
  const resume = useServices().loginResume.read();
  const { title, sections } = TEXTS[document];
  useDocumentTitle(title);
  useAnchor(page);

  return (
    <main ref={page} className={styles.page} data-legal="">
      {/* À l’impression, un tableau : son en-tête revient sur chaque page, à sa propre place. */}
      <div className={styles.sheet}>
        {!isValidated(document) && (
          <div className={styles.stamp} data-testid="print-stamp" aria-hidden="true">
            <p>{t('legalPage.draft')}</p>
          </div>
        )}
        <div className={styles.body}>
          {!isValidated(document) && (
            <div className={styles.draft} role="note">
              <TriangleAlert size={24} />
              <p>
                <strong>{t('legalPage.draft')}</strong>
                <br />
                {t('legalPage.draftText')}
              </p>
            </div>
          )}
          <h1 tabIndex={-1}>{title}</h1>
          <VersionLine document={document} />
          {resume && (
            <Link className={styles.link} to="/connexion" replace state={{ from: resume.from }}>
              <ArrowLeft size={22} />
              {t('legalPage.back')}
            </Link>
          )}
          <nav aria-label={t('legalPage.summary')}>
            <ul className={styles.toc}>
              {sections.map((section) => (
                <li key={section.id}>
                  <Link to={`#${document}-${section.id}`}>{section.title}</Link>
                </li>
              ))}
            </ul>
          </nav>
          <LegalSections document={document} />
          <Link className={styles.link} to={OTHER[document].to}>
            {t(OTHER[document].label)}
          </Link>
        </div>
      </div>
    </main>
  );
}
