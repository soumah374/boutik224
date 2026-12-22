import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../api/errors';
import { ReferentialsGate } from './ReferentialsGate';
import { ShopForm } from './ShopForm';
import { useCreateShop } from './shopApi';
import { createPayload, emptyValues } from './formModel';

export default function ShopCreatePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const create = useCreateShop();
  const initial = useMemo(emptyValues, []);

  return (
    <main>
      <h1>{t('shop.form.createTitle')}</h1>
      <ReferentialsGate>
        {({ communes, trades }) => (
          <ShopForm
            initial={initial}
            communes={communes}
            trades={trades}
            submitLabel={t('shop.form.create')}
            pendingLabel={t('shop.form.creating')}
            onSubmit={async (values) => {
              try {
                await create.mutateAsync(createPayload(values));
              } catch (error) {
                if (error instanceof ApiError && error.code === 'shop_exists') {
                  navigate('/vitrine', { replace: true, state: { notice: 'exists' } });
                  return;
                }
                throw error;
              }
              navigate('/vitrine', { replace: true, state: { notice: 'created' } });
            }}
          />
        )}
      </ReferentialsGate>
    </main>
  );
}
