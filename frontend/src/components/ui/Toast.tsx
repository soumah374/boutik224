import { CircleAlert, CircleCheck, Info, X } from 'lucide-react';
import { useEffect, useRef, useState, type FocusEvent } from 'react';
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

/**
 * Le message affiché. Démonté à la fermeture : survol et focus ne lui survivent donc pas et le
 * message suivant repart avec sa minuterie.
 */
function Body({ kind, message, onClose, duration = 5000 }: Omit<Props, 'open'>) {
  const { t } = useTranslation();
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const held = hovered || focused;
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });
  useEffect(() => {
    if (held || kind === 'error') return;
    const timer = setTimeout(() => close.current(), duration);
    return () => clearTimeout(timer);
  }, [held, kind, duration, message]);

  // Où rendre le focus à la fermeture : là d'où il est venu, sinon là où il était à l'ouverture.
  const opener = useRef<Element | null>(null);
  const cameFrom = useRef<Element | null>(null);
  useEffect(() => {
    opener.current = document.activeElement;
  }, []);
  const focus = (event: FocusEvent<HTMLDivElement>) => {
    const from = event.relatedTarget;
    if (from && !event.currentTarget.contains(from)) cameFrom.current = from;
    setFocused(true);
  };
  const dismiss = () => {
    const target = [cameFrom.current, opener.current].find(
      (el): el is HTMLElement =>
        el instanceof HTMLElement && el !== document.body && el.isConnected,
    );
    target?.focus({ preventScroll: true });
    onClose();
  };

  const Icon = ICONS[kind];
  return (
    <div
      className={cx(styles.toast, styles[kind])}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={focus}
      onBlur={() => setFocused(false)}
    >
      <Icon size={24} />
      <p className={styles.message}>{message}</p>
      <Button variant="quiet" icon={X} onClick={dismiss}>
        {t('ui.close')}
      </Button>
    </div>
  );
}

/** Message temporaire. La zone d'annonce reste en place pour que le message soit lu. */
export function Toast({ open, ...body }: Props) {
  return (
    <div role={body.kind === 'error' ? 'alert' : 'status'} className={styles.region}>
      {open && <Body {...body} />}
    </div>
  );
}
