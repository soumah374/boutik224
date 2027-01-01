import { Fragment, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { LEGAL, type LegalInfo } from '../../config/legal';
import styles from './Legal.module.css';
import './legalTexts';
import { isValidated } from './legalState';
import privacy from './texts/privacy.json';
import terms from './texts/terms.json';

export const TEXTS = { terms, privacy };
export type TextKey = keyof typeof TEXTS;

/** Remplace `{champ}` par la configuration ; ce qui manque se voit. */
function Filled({ text }: { text: string }) {
  const { t } = useTranslation();
  return text.split(/\{([a-zA-Z]+)\}/).map((part, index) => {
    if (index % 2 === 0) return <Fragment key={index}>{part}</Fragment>;
    return (
      LEGAL.info[part as keyof LegalInfo] || (
        <mark key={index} className={styles.missing}>
          {t('legalPage.missing', { what: t(`legalPage.info.${part}`) })}
        </mark>
      )
    );
  });
}

/** « Version du 1er janvier 2027 », précédé de « Projet de » tant que le texte n'est pas validé. */
export function VersionLine({ document }: { document: TextKey }) {
  const { t } = useTranslation();
  const [day, correction] = LEGAL.documents[document].version.split('.');
  const date = new Intl.DateTimeFormat('fr-GN', { dateStyle: 'long', timeZone: 'UTC' }).format(
    new Date(`${day}T00:00:00Z`),
  );
  // Le premier du mois s'écrit « 1er » : `Intl` écrit « 1 ».
  const written = date.replace(/^1 /, '1er ');
  const key = isValidated(document) ? 'legalPage.version' : 'legalPage.draftVersion';
  return (
    <p className={styles.version}>
      {t(key, { date: written })}
      {correction && t('legalPage.correction', { n: correction })}
    </p>
  );
}

/** Les parties d'un texte, chacune avec son résumé en tête. `level` : niveau de leurs titres. */
export function LegalSections({ document, level = 2 }: { document: TextKey; level?: 2 | 3 }) {
  const { t } = useTranslation();
  const Title = `h${level}` as const;
  // Dans la demande d'accord, deux textes aux parties homonymes : pas de régions en double.
  const Part = level === 2 ? 'section' : 'div';
  return TEXTS[document].sections.map(({ id, title, summary, body }): ReactNode => {
    const heading = `${document}-${id}`;
    return (
      <Part
        key={id}
        id={heading}
        className={styles.section}
        {...(level === 2 && { 'aria-labelledby': `${heading}-t` })}
      >
        <Title id={`${heading}-t`} tabIndex={-1}>
          {title}
        </Title>
        <p className={styles.summary}>
          <strong>{t('legalPage.inShort')}</strong> : <Filled text={summary} />
        </p>
        {body.map((block, index) =>
          typeof block === 'string' ? (
            <p key={index}>
              <Filled text={block} />
            </p>
          ) : (
            <ul key={index}>
              {block.map((item) => (
                <li key={item}>
                  <Filled text={item} />
                </li>
              ))}
            </ul>
          ),
        )}
      </Part>
    );
  });
}
