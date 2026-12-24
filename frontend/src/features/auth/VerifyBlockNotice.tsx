import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { waitText } from '../../api/errors';
import type { VerifyBlock } from './verifyBlocks';

interface VerifyBlockNoticeProps {
  block: VerifyBlock;
  remaining: number;
  /** À l'étape du numéro : ce qu'il reste possible de toucher. */
  phoneHint?: string;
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

/** Texte du blocage selon l'étape et ce que la personne vient de tenter. */
function messageKey(block: VerifyBlock, onPhoneStep: boolean) {
  const suffix = block.delayKnown ? '' : 'Unknown';
  if (!onPhoneStep && block.teamCode) return `auth.block.teamCode${suffix}`;
  if (!onPhoneStep && block.teamCodeRefused) return `auth.block.teamCodeRefused${suffix}`;
  return `auth.block.wait${suffix}`;
}

/** Attente imposée : temps restant à l'écran (hors zone vivante), annonce à part. */
export function VerifyBlockNotice({ block, remaining, phoneHint }: VerifyBlockNoticeProps) {
  const { t } = useTranslation();
  const message = t(messageKey(block, phoneHint !== undefined), { wait: waitText(remaining) });
  const full = phoneHint ? `${message} ${phoneHint}` : message;

  return (
    <>
      <p id="verify-wait" data-testid="verify-wait" className="field-error">
        {full}
      </p>
      {/* Rien à annoncer quand la personne vient de rouvrir elle-même la saisie. */}
      {(phoneHint !== undefined || !block.teamCode) && <Announcement text={full} />}
    </>
  );
}
