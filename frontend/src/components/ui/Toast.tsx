import { CircleAlert, CircleCheck, Info, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { cx } from './cx';
import styles from './Toast.module.css';

export type ToastKind = 'success' | 'info' | 'error';

const ICONS = { success: CircleCheck, info: Info, error: CircleAlert };

interface Props {
  open: boolean;
  kind: ToastKind;
  message: string;
  onClose: () => void;
  /** Millisecondes avant disparition. Une erreur reste jusqu'à sa fermeture. */
  duration?: number;
}

/** Message temporaire. La zone d'annonce reste en place pour que le message soit lu. */
export function Toast({ open, kind, message, onClose, duration = 5000 }: Props) {
  const { t } = useTranslation();
  const [held, setHeld] = useState(false);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    if (!open || held || kind === 'error') return;
    const timer = setTimeout(() => close.current(), duration);
    return () => clearTimeout(timer);
  }, [open, held, kind, duration, message]);

  const Icon = ICONS[kind];
  return (
    <div role={kind === 'error' ? 'alert' : 'status'} className={styles.region}>
      {open && (
        <div
          className={cx(styles.toast, styles[kind])}
          onMouseEnter={() => setHeld(true)}
          onMouseLeave={() => setHeld(false)}
          onFocus={() => setHeld(true)}
          onBlur={() => setHeld(false)}
        >
          <Icon size={24} />
          <p className={styles.message}>{message}</p>
          <Button variant="quiet" icon={X} onClick={onClose}>
            {t('ui.close')}
          </Button>
        </div>
      )}
    </div>
  );
}
