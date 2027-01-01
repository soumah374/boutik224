import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { cx } from '../ui/cx';
import styles from './LegalLinks.module.css';

interface Props {
  className?: string | undefined;
  /** Depuis un formulaire rempli : les textes s'ouvrent à côté, la saisie reste. */
  newWindow?: boolean;
  onFollow?: () => void;
}

const LINKS = [
  ['/conditions', 'legal.terms'],
  ['/confidentialite', 'legal.privacy'],
] as const;

export function LegalLinks({ className, newWindow = false, onFollow }: Props) {
  const { t } = useTranslation();
  return (
    <ul className={cx(styles.links, className)}>
      {LINKS.map(([to, label]) => (
        <li key={to}>
          <Link
            to={to}
            onClick={onFollow}
            {...(newWindow && { target: '_blank', rel: 'noopener' })}
          >
            {t(label)}
            {newWindow && ` ${t('legal.newWindow')}`}
          </Link>
        </li>
      ))}
    </ul>
  );
}
