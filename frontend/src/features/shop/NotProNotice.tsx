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

/** Une vitrine fermée ne se modifie plus : ne pas le proposer. */
export function NotProNotice({ closed = false }: { closed?: boolean }) {
  const { t } = useTranslation();
  return <p className={styles.notice}>{t(closed ? 'shop.notProClosed' : 'shop.notPro')}</p>;
}
