import type { TFunction } from 'i18next';

export const MAX_CAPTION = 200;

/** Message si la légende est trop longue ; en caractères, comme le serveur les compte. */
export function captionError(text: string, t: TFunction): string | undefined {
  const extra = Array.from(text.trim()).length - MAX_CAPTION;
  return extra > 0
    ? t('realizations.caption.tooLong', { max: MAX_CAPTION, count: extra })
    : undefined;
}
