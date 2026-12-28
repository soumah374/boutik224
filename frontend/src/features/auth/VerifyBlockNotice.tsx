import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { waitText } from '../../api/errors';
import type { CodePath, VerifyBlock } from './verifyBlocks';

interface VerifyBlockNoticeProps {
  block: VerifyBlock;
  remaining: number;
  path: CodePath;
}

/** Durée laissée aux lecteurs d'écran pour saisir l'annonce avant de la retirer. */
const ANNOUNCEMENT_MS = 3000;

/** Annonce lue une seule fois : texte figé à l'apparition, puis vidé pour ne pas être relu. */
function Announcement({ text }: { text: string }) {
  const [announced, setAnnounced] = useState(text);
  useEffect(() => {
    const timer = setTimeout(() => setAnnounced(''), ANNOUNCEMENT_MS);
    return () => clearTimeout(timer);
  }, []);
  return (
    <p className="sr-only" role="alert">
      {announced}
    </p>
  );
}

/** Texte du blocage selon la sorte de code et ce que la personne vient de tenter. */
function messageKey(block: VerifyBlock, path: CodePath) {
  const suffix = block.delayKnown ? '' : 'Unknown';
  if (path === 'sms') return `auth.block.wait${suffix}`;
  if (block.teamCode) return 'auth.block.teamCode';
  if (block.teamCodeRefused) return `auth.block.teamCodeRefused${suffix}`;
  return `auth.block.teamWait${suffix}`;
}

/** Attente imposée : temps restant à l'écran (hors zone vivante), annonce à part. */
export function VerifyBlockNotice({ block, remaining, path }: VerifyBlockNoticeProps) {
  const { t } = useTranslation();
  const message = t(messageKey(block, path), { wait: waitText(remaining) });
  // Les codes de l'équipe sont comptés à part : c'est la sortie d'un blocage des SMS.
  const full = path === 'sms' ? `${message} ${t('auth.block.smsHint')}` : message;

  return (
    <>
      <p id="verify-wait" data-testid="verify-wait" className="field-error">
        {full}
      </p>
      {/* Rien à annoncer quand la personne vient de rouvrir elle-même la saisie. */}
      {!block.teamCode && <Announcement text={full} />}
    </>
  );
}
