import { Share2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import styles from './PublicShop.module.css';

/** Partage du téléphone, sinon copie du lien, sinon le lien à recopier. */
export function ShareButton({ id, title }: { id: number; title: string }) {
  const { t } = useTranslation();
  const [message, setMessage] = useState('');
  const url = `${window.location.origin}/shops/${id}`;

  const share = async () => {
    setMessage('');
    if (navigator.share) {
      try {
        return await navigator.share({ title, url });
      } catch (error) {
        // La personne a refermé le partage : ne rien faire de plus.
        if ((error as Error).name === 'AbortError') return;
      }
    }
    try {
      await navigator.clipboard.writeText(url);
      setMessage(t('publicShop.copied'));
    } catch {
      setMessage(t('publicShop.copyByHand', { url }));
    }
  };

  return (
    <div>
      <Button variant="secondary" icon={Share2} onClick={() => void share()}>
        {t('publicShop.share')}
      </Button>
      <p role="status" className={styles.feedback}>
        {message}
      </p>
    </div>
  );
}
