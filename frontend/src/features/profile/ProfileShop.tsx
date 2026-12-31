import { Store } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { useMyShop } from '../shop/shopApi';
import styles from './Profile.module.css';

/**
 * L'entrée vers sa vitrine, ou vers sa création. Un autre rôle que `pro` peut avoir gardé la
 * sienne (remis en client) : elle n'est demandée qu'ici, pas à chaque page.
 */
export function ProfileShop({ role }: { role: string }) {
  const { t } = useTranslation();
  const pro = role === 'pro';
  const mine = useMyShop({ enabled: !pro });
  const owner = pro || Boolean(mine.data);
  // Tant que la lecture est en cours, ne pas inviter à créer ce qui existe peut-être déjà. En
  // échec ou hors ligne, l'entrée s'affiche : l'écran de création contrôle à son tour.
  const reading = !pro && mine.isPending && mine.fetchStatus === 'fetching';
  if (reading || (!owner && role !== 'client')) return null;
  return (
    <section className={styles.card} aria-labelledby="profile-shop-title">
      <h2 id="profile-shop-title">{t(owner ? 'profile.shop.title' : 'profile.present.title')}</h2>
      <p className={styles.muted}>{t(owner ? 'profile.shop.text' : 'profile.present.text')}</p>
      <ButtonLink variant="secondary" icon={Store} to={owner ? '/vitrine' : '/vitrine/nouvelle'}>
        {t(owner ? 'profile.myShop' : 'shop.present.title')}
      </ButtonLink>
    </section>
  );
}
