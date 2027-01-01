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

interface Props {
  status?: string | undefined;
  hasPhoto?: boolean;
}

/** Ce qui reste permis dépend de l'état de la vitrine : rien d'autre n'est promis. */
function textKey({ status, hasPhoto }: Props): string {
  if (status === 'closed') return 'shop.notProClosed';
  if (status === 'active' || status === 'suspended') return `shop.notPro.${status}`;
  if (status === 'registered' || status === 'phone_verified') {
    return hasPhoto ? 'shop.notPro.pending' : 'shop.notPro.pendingNoPhoto';
  }
  return 'shop.notPro.general';
}

export function NotProNotice(props: Props) {
  const { t } = useTranslation();
  return <p className={styles.notice}>{t(textKey(props))}</p>;
}
