import { LoaderCircle, type LucideIcon } from 'lucide-react';
import { forwardRef, type ButtonHTMLAttributes, type MouseEvent } from 'react';
import { useTranslation } from 'react-i18next';
import styles from './Button.module.css';
import { cx } from './cx';

export type ButtonVariant = 'primary' | 'secondary' | 'quiet' | 'danger';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /** Pictogramme à côté du mot ; la maquette s'en passe sur les actions secondaires. */
  icon?: LucideIcon;
  children: string;
  variant?: ButtonVariant;
  loading?: boolean;
  loadingLabel?: string;
}

/** Bouton de 48 px. En chargement, il reste atteignable au clavier mais n'agit plus. */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    icon: Icon,
    children,
    variant = 'primary',
    loading = false,
    loadingLabel,
    type = 'button',
    className,
    onClick,
    ...rest
  },
  ref,
) {
  const { t } = useTranslation();
  const Shown = loading ? LoaderCircle : Icon;
  const click = (event: MouseEvent<HTMLButtonElement>) => {
    if (loading) event.preventDefault();
    else onClick?.(event);
  };
  return (
    <button
      {...rest}
      ref={ref}
      type={type}
      data-variant={variant}
      className={cx(styles.button, styles[variant], className)}
      aria-busy={loading || undefined}
      aria-disabled={loading || rest['aria-disabled'] || undefined}
      onClick={click}
    >
      {Shown && <Shown className={cx(styles.icon, loading && styles.spin)} size={22} />}
      <span>{loading ? (loadingLabel ?? t('ui.working')) : children}</span>
    </button>
  );
});
