import { useTranslation } from 'react-i18next';
import { useProfile } from '../profile/profileApi';
import styles from './Shop.module.css';

/**
 * Propriétaire qui n'est plus professionnel (remis en client, équipe). Rien n'est affirmé tant que
 * le rôle est relu ou illisible.
 */
export function useNotPro(): boolean {
  const { data, isFetching, isError } = useProfile();
  return data !== undefined && !isFetching && !isError && data.role !== 'pro';
}

export function NotProNotice() {
  const { t } = useTranslation();
  return <p className={styles.notice}>{t('shop.notPro')}</p>;
}
