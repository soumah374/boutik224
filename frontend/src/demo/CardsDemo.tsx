/** Le tampon d'essai de la maquette : aucun service derrière. Jamais livré en production. */
import { Stamp } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../components/ui/Button';
import { Toast } from '../components/ui/Toast';
import i18n from '../i18n';
import type { CardView } from '../features/loyalty/cards';
import { addDemoStamp } from './cards';
import texts from './cards.json';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

export default function CardsDemo({ card, onStamped }: { card: CardView; onStamped: () => void }) {
  const { t } = useTranslation();
  const [told, setTold] = useState(false);
  const full = card.stamps >= card.total;
  return (
    <>
      {/* « aria-disabled » : carte pleine, le bouton garde le focus au lieu de le perdre. */}
      <Button
        icon={Stamp}
        aria-disabled={full}
        onClick={() => {
          if (full) return;
          addDemoStamp(card.id);
          onStamped();
          setTold(true);
        }}
      >
        {t('demoCards.stamp')}
      </Button>
      <Toast
        open={told}
        kind="success"
        message={t('demoCards.added')}
        onClose={() => setTold(false)}
      />
    </>
  );
}
