import { ArrowDown, Check, RefreshCw } from 'lucide-react';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { FieldMessage } from '../../components/ui/FieldMessage';
import styles from './Legal.module.css';
import type { PendingDocument } from './legalApi';
import { LegalSections, TEXTS, VersionLine } from './LegalDocument';
import { useAcceptance } from './useAcceptance';

/** Les textes en attente, en entier, puis la case : jamais cochée d'avance. */
export function ConsentForm({ pending }: { pending: PendingDocument[] }) {
  const { t } = useTranslation();
  const shown = [...pending].sort((a, b) => b.document.localeCompare(a.document));
  const key = shown.map(({ document, version }) => `${document} ${version}`).join();
  /** La case vaut pour les textes affichés quand elle a été cochée, pas pour d'autres. */
  const [agreed, setAgreed] = useState<string>();
  const checked = agreed === key;
  const box = useRef<HTMLInputElement>(null);
  const { problem, sending, send, require, check, forget } = useAcceptance(() =>
    setAgreed(undefined),
  );
  const label = shown.length > 1 ? 'both' : shown[0]?.document;

  if (problem?.kind === 'notPublished') {
    return (
      <>
        <p role="status">{t('consent.notPublished')}</p>
        <Button icon={Check} onClick={forget}>
          {t('consent.continue')}
        </Button>
      </>
    );
  }

  const message = () => {
    if (!problem || problem.kind === 'required') return null;
    if (problem.kind === 'refused') return messageFor(problem.error);
    return t(`consent.${problem.kind}`);
  };

  return (
    <>
      <p>{t('consent.intro')}</p>
      <Button
        variant="secondary"
        icon={ArrowDown}
        onClick={() => {
          box.current?.focus();
          box.current?.scrollIntoView?.({ block: 'center' });
        }}
      >
        {t('consent.jump')}
      </Button>
      {shown.map(({ document }) => (
        <article key={document} className={styles.document} aria-labelledby={`consent-${document}`}>
          <h2 id={`consent-${document}`}>{TEXTS[document].title}</h2>
          <VersionLine document={document} />
          <LegalSections document={document} level={3} />
        </article>
      ))}
      <form
        className={styles.consent}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (!checked) {
            require();
            box.current?.focus();
          } else void send(shown);
        }}
      >
        <label className="choice">
          <input
            ref={box}
            type="checkbox"
            checked={checked}
            onChange={(event) => setAgreed(event.target.checked ? key : undefined)}
            required
            aria-required="true"
            aria-invalid={(problem?.kind === 'required' && !checked) || undefined}
            aria-describedby={problem?.kind === 'required' ? 'consent-error' : undefined}
          />
          {t(`consent.box.${label}`)}
        </label>
        <FieldMessage
          id="consent-error"
          error={problem?.kind === 'required' && !checked ? t('consent.required') : undefined}
        />
        {message() && <p role="alert">{message()}</p>}
        {problem?.kind === 'unknown' ? (
          <Button variant="secondary" icon={RefreshCw} disabled={sending} onClick={check}>
            {t('consent.check')}
          </Button>
        ) : (
          <Button icon={Check} type="submit" disabled={sending}>
            {t(sending ? 'consent.sending' : 'consent.accept')}
          </Button>
        )}
      </form>
    </>
  );
}
