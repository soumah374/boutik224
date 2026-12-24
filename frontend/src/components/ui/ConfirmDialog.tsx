import { X, type LucideIcon } from 'lucide-react';
import { useId } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { FieldMessage } from './FieldMessage';
import styles from './Overlay.module.css';
import { useModal } from './useModal';

interface Props {
  open: boolean;
  title: string;
  description: string;
  confirmLabel: string;
  confirmIcon: LucideIcon;
  onConfirm: () => void;
  onCancel: () => void;
  danger?: boolean;
  loading?: boolean;
  error?: string;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel,
  confirmIcon,
  onConfirm,
  onCancel,
  danger,
  loading,
  error,
}: Props) {
  const { t } = useTranslation();
  const id = useId();
  // Pendant l'envoi, ni Échap ni « Annuler » : le résultat doit rester visible.
  const cancel = () => {
    if (!loading) onCancel();
  };
  const ref = useModal(open, cancel);
  if (!open) return null;
  return createPortal(
    <div className={styles.dialogLayer}>
      <div className={styles.scrim} aria-hidden="true" />
      <div
        ref={ref}
        className={styles.dialog}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        aria-describedby={`${id}-description`}
        tabIndex={-1}
      >
        <h2 id={`${id}-title`} className={styles.title}>
          {title}
        </h2>
        <p id={`${id}-description`}>{description}</p>
        {error && (
          <div role="alert">
            <FieldMessage id={`${id}-error`} error={error} announce={false} />
          </div>
        )}
        <div className={styles.actions}>
          <Button variant="secondary" icon={X} onClick={cancel} disabled={loading} data-autofocus>
            {t('common.cancel')}
          </Button>
          <Button
            variant={danger ? 'danger' : 'primary'}
            icon={confirmIcon}
            loading={loading}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
