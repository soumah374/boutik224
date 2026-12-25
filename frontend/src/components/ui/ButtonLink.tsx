import type { LucideIcon } from 'lucide-react';
import { Link, type LinkProps } from 'react-router-dom';
import type { ButtonVariant } from './Button';
import styles from './Button.module.css';
import { cx } from './cx';

interface Props extends LinkProps {
  icon?: LucideIcon;
  children: string;
  variant?: ButtonVariant;
}

/** Lien vers une page, à l'apparence d'un bouton. */
export function ButtonLink({
  icon: Icon,
  children,
  variant = 'primary',
  className,
  ...rest
}: Props) {
  return (
    <Link
      {...rest}
      data-variant={variant}
      className={cx(styles.button, styles[variant], className)}
    >
      {Icon && <Icon className={styles.icon} size={22} />}
      <span>{children}</span>
    </Link>
  );
}
