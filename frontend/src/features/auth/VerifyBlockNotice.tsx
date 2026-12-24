import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { waitText } from '../../api/errors';
import type { VerifyBlock } from './verifyBlocks';

interface VerifyBlockNoticeProps {
  block: VerifyBlock;
  remaining: number;
  /** Indication ajoutée au texte visible (étape du numéro). */
  hint?: string;
}

/** Annonce lue une seule fois : son texte est figé à l'apparition. */
function Announcement({ text }: { text: string }) {
  const [initial] = useState(text);
  return (
    <p className="sr-only" role="alert">
      {initial}
    </p>
  );
}

/** Attente imposée : temps restant à l'écran (hors zone vivante), annonce à part. */
export function VerifyBlockNotice({ block, remaining, hint }: VerifyBlockNoticeProps) {
  const { t } = useTranslation();
  const known = block.delayKnown;
  const wait = waitText(remaining);
  const message = block.teamCode
    ? t(known ? 'auth.block.teamCode' : 'auth.block.teamCodeUnknown', { wait })
    : t(known ? 'auth.block.wait' : 'auth.block.waitUnknown', { wait });

  return (
    <>
      <p id="verify-wait" data-testid="verify-wait" className="field-error">
        {hint ? `${message} ${hint}` : message}
      </p>
      {!block.teamCode && <Announcement text={message} />}
    </>
  );
}
