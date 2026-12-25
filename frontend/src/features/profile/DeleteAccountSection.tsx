import { Trash2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { messageFor } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import styles from './Profile.module.css';
import { useDeleteAccount } from './profileApi';
import { useEndSession } from './useEndSession';

/** Double confirmation : ouvrir le panneau, puis cocher la case avant le bouton définitif. */
export function DeleteAccountSection() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [understood, setUnderstood] = useState(false);
  const remove = useDeleteAccount();
  const endSession = useEndSession();
  const openButton = useRef<HTMLButtonElement>(null);
  const cancelButton = useRef<HTMLButtonElement>(null);

  const wasOpen = useRef(false);
  useEffect(() => {
    // Ouverture : focus sur l'option sûre (Annuler) ; fermeture : retour au bouton d'origine.
    if (open) cancelButton.current?.focus();
    else if (wasOpen.current) openButton.current?.focus();
    wasOpen.current = open;
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !remove.isPending) close();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  });

  const close = () => {
    setOpen(false);
    setUnderstood(false);
    remove.reset();
  };

  if (!open) {
    return (
      <Button ref={openButton} variant="danger" icon={Trash2} onClick={() => setOpen(true)}>
        {t('profile.delete.open')}
      </Button>
    );
  }
  return (
    <div
      className={cx(styles.card, styles.confirm)}
      role="alertdialog"
      aria-labelledby="delete-title"
      aria-describedby="delete-warning"
    >
      <h2 id="delete-title">{t('profile.delete.title')}</h2>
      <p id="delete-warning">{t('profile.delete.warning')}</p>
      <label className="switch" htmlFor="delete-understood">
        <input
          id="delete-understood"
          type="checkbox"
          checked={understood}
          onChange={(e) => setUnderstood(e.target.checked)}
        />
        {t('profile.delete.understand')}
      </label>
      {remove.isError && <p role="alert">{messageFor(remove.error)}</p>}
      <div className={styles.actions}>
        <Button
          variant="danger"
          icon={Trash2}
          disabled={!understood || remove.isPending}
          onClick={() => remove.mutate(undefined, { onSuccess: () => endSession('/') })}
        >
          {remove.isPending ? t('profile.delete.deleting') : t('profile.delete.confirm')}
        </Button>
        <Button ref={cancelButton} variant="secondary" disabled={remove.isPending} onClick={close}>
          {t('common.cancel')}
        </Button>
      </div>
    </div>
  );
}
