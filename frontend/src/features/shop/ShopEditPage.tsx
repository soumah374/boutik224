import { ArrowLeft } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { ButtonLink } from '../../components/ui/ButtonLink';
import { cx } from '../../components/ui/cx';
import styles from '../../components/ui/Panels.module.css';
import { RetryButton } from '../../components/ui/RetryButton';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { heldFrom, mergeHeld } from './formChoices';
import { NoShop } from './NoShop';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import { useMyShop, useUpdateShop, type Shop } from './shopApi';
import { useShopDraft } from './shopDraft';
import { patchPayload, valuesFromShop } from './formModel';

function EditForm({ shop }: { shop: Shop }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const update = useUpdateShop();
  const stillOnPage = useStillOnPage();
  const draft = useShopDraft();
  // Ce que le formulaire montrait à l'ouverture, et non la vitrine relue depuis : sinon un champ
  // resté tel quel serait renvoyé et annulerait un enregistrement plus récent.
  const [initial, setInitial] = useState(() => valuesFromShop(shop));
  // Gardé de l'ouverture : la réponse à un retrait ne nomme plus ce qui peut encore être recoché.
  const [heldAtOpen] = useState(() => heldFrom(shop));
  const held = mergeHeld(heldFrom(shop), heldAtOpen);

  return (
    <ReferentialsGate>
      {({ communes, trades }) => (
        <ShopForm
          initial={initial}
          communes={communes}
          trades={trades}
          held={held}
          submitLabel={t('shop.form.save')}
          pendingLabel={t('shop.form.saving')}
          onSubmit={async (values) => {
            const patch = patchPayload(initial, values);
            if (Object.keys(patch).length === 0) return t('shop.form.unchanged');
            const outdated = await draft.send(() =>
              update.mutateAsync({ shopId: shop.id, body: patch }),
            );
            setInitial(values);
            if (outdated) return t('shop.form.savedExceptNew');
            if (stillOnPage()) {
              navigate('/vitrine', { replace: true, state: { notice: 'saved' } });
            }
          }}
        />
      )}
    </ReferentialsGate>
  );
}

export default function ShopEditPage() {
  const { t } = useTranslation();
  const mine = useMyShop();

  let content;
  if (mine.isPending) {
    content = (
      <div role="status" aria-label={t('shop.form.loading')} aria-busy="true">
        <div className="skeleton" />
        <div className="skeleton" />
      </div>
    );
  } else if (mine.isError) {
    content = (
      <div>
        <p role="alert">{messageFor(mine.error)}</p>
        <RetryButton error={mine.error} onRetry={() => void mine.refetch()} />
      </div>
    );
  } else if (mine.data === null) {
    content = <NoShop />;
  } else if (mine.data.status === 'closed') {
    content = (
      <>
        <p role="alert">{t('shop.form.closed')}</p>
        <ButtonLink icon={ArrowLeft} to="/vitrine">
          {t('shop.form.back')}
        </ButtonLink>
      </>
    );
  } else {
    content = <EditForm shop={mine.data} />;
  }

  return (
    <main className={cx(styles.page, styles.narrow)}>
      <h1>{t('shop.form.editTitle')}</h1>
      {content}
    </main>
  );
}
