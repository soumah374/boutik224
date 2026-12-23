import { Check, LoaderCircle, RotateCcw, X } from 'lucide-react';
import { useId, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { FieldMessage } from './FieldMessage';
import styles from './Overlay.module.css';
import { useModal } from './useModal';

interface Props {
  open: boolean;
  onClose: () => void;
  onApply: () => void;
  onReset: () => void;
  /** Les champs de filtre. */
  children: ReactNode;
  loading?: boolean;
  error?: string;
}

/** Filtres en panneau bas. */
export function FilterSheet({ open, onClose, onApply, onReset, children, loading, error }: Props) {
  const { t } = useTranslation();
  const titleId = useId();
  const ref = useModal(open, onClose);
  if (!open) return null;
  return createPortal(
    <div className={styles.sheetLayer}>
      {/* Raccourci à la souris ; au clavier : Échap ou le bouton Fermer. */}
      <div className={styles.scrim} onClick={onClose} aria-hidden="true" />
      <div
        ref={ref}
        className={styles.sheet}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <div className={styles.header}>
          <h2 id={titleId} className={styles.title}>
            {t('ui.filters.title')}
          </h2>
          <Button variant="quiet" icon={X} onClick={onClose}>
            {t('ui.close')}
          </Button>
        </div>
        <div className={styles.content}>
          {loading && (
            <p role="status">
              <LoaderCircle size={20} /> {t('ui.loading')}
            </p>
          )}
          {children}
          {error && (
            <div role="alert">
              <FieldMessage id={`${titleId}-error`} error={error} announce={false} />
            </div>
          )}
        </div>
        <div className={styles.actions}>
          <Button variant="secondary" icon={RotateCcw} onClick={onReset}>
            {t('ui.filters.reset')}
          </Button>
          <Button icon={Check} onClick={onApply} disabled={loading}>
            {t('ui.filters.apply')}
          </Button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
