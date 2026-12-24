import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router-dom';
import { messageFor } from '../../api/errors';
import { RetryButton } from '../../components/ui/RetryButton';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { NoShop } from './NoShop';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import { useMyShop, useUpdateShop, type Shop } from './shopApi';
import { patchPayload, valuesFromShop } from './formModel';

function EditForm({ shop }: { shop: Shop }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const update = useUpdateShop(shop.id);
  const stillOnPage = useStillOnPage();
  const initial = useMemo(() => valuesFromShop(shop), [shop]);

  return (
    <ReferentialsGate>
      {({ communes, trades }) => (
        <ShopForm
          initial={initial}
          communes={communes}
          trades={trades}
          submitLabel={t('shop.form.save')}
          pendingLabel={t('shop.form.saving')}
          onSubmit={async (values) => {
            const patch = patchPayload(initial, values);
            if (Object.keys(patch).length === 0) return t('shop.form.unchanged');
            await update.mutateAsync(patch);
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
        <Link className="button" to="/vitrine">
          {t('shop.form.back')}
        </Link>
      </>
    );
  } else {
    content = <EditForm shop={mine.data} />;
  }

  return (
    <main>
      <h1>{t('shop.form.editTitle')}</h1>
      {content}
    </main>
  );
}
