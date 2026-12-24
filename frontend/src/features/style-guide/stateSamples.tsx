import { CircleAlert, CircleCheck, Info, Search, SlidersHorizontal, Trash2 } from 'lucide-react';
import { useContext, useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { BottomNav } from '../../components/ui/BottomNav';
import { Button } from '../../components/ui/Button';
import { ConfirmDialog } from '../../components/ui/ConfirmDialog';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { FilterSheet } from '../../components/ui/FilterSheet';
import { OfflineBanner } from '../../components/ui/OfflineBanner';
import { Skeleton } from '../../components/ui/Skeleton';
import { Toast, type ToastKind } from '../../components/ui/Toast';
import { demoCommunes, demoNav, demoRows, demoTrades, type DemoRow } from '../../demo/data';
import { formatGnf } from '../../lib/money';
import { PanelContext } from './panel';
import { Section } from './Section';
import styles from './StylePage.module.css';

const nothing = () => undefined;

function Select({ label, options }: { label: string; options: string[] }) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      <select id={id}>
        <option value="">{t('styleGuide.filters.any')}</option>
        {options.map((option) => (
          <option key={option}>{option}</option>
        ))}
      </select>
    </div>
  );
}

function FilterFields() {
  const { t } = useTranslation();
  const label = (key: string) => t(`styleGuide.filters.${key}`);
  return (
    <>
      <Select label={label('commune')} options={demoCommunes} />
      <Select label={label('trade')} options={demoTrades.map((d) => d.label)} />
      <Select
        label={label('distance')}
        options={[1, 3, 5].map((n) => t('styleGuide.filters.km', { n }))}
      />
      <Select
        label={label('rating')}
        options={[3, 4].map((value) => t('ui.rating.value', { value }))}
      />
      <Select label={label('price')} options={[50000, 150000, 500000].map(formatGnf)} />
    </>
  );
}

export function OverlaySamples() {
  const { t } = useTranslation();
  const [sheet, setSheet] = useState<'normal' | 'error'>();
  const [confirm, setConfirm] = useState(false);
  const [current, setCurrent] = useState(demoNav[0]!.to);
  const [removed, setRemoved] = useState(false);
  const close = () => setSheet(undefined);
  const action = (key: string) => t(`styleGuide.actions.${key}`);
  const { name } = useContext(PanelContext);
  return (
    <Section name="navigation">
      {/* Les liens de démonstration changent seulement l'ancre de la page. */}
      <div
        onClickCapture={(e) => {
          const href = (e.target as HTMLElement).closest('a')?.getAttribute('href');
          if (href) setCurrent(href.slice(href.indexOf('#')));
        }}
        role="presentation"
      >
        <BottomNav
          items={demoNav}
          current={current}
          label={t('styleGuide.nav', { panel: name.toLowerCase() })}
        />
      </div>
      <div className={styles.row}>
        <Button variant="secondary" icon={SlidersHorizontal} onClick={() => setSheet('normal')}>
          {action('filter')}
        </Button>
        <Button variant="quiet" icon={CircleAlert} onClick={() => setSheet('error')}>
          {action('filterError')}
        </Button>
        <Button variant="danger" icon={Trash2} onClick={() => setConfirm(true)}>
          {action('remove')}
        </Button>
      </div>
      <Toast
        open={removed}
        kind="success"
        message={t('styleGuide.toast.removed')}
        onClose={() => setRemoved(false)}
      />
      <FilterSheet
        open={sheet !== undefined}
        onClose={close}
        onApply={close}
        onReset={nothing}
        error={sheet === 'error' ? t('styleGuide.filters.failed') : undefined}
      >
        <FilterFields />
      </FilterSheet>
      <ConfirmDialog
        open={confirm}
        title={t('styleGuide.confirm.title')}
        description={t('styleGuide.confirm.text')}
        confirmLabel={t('styleGuide.confirm.accept')}
        confirmIcon={Trash2}
        danger
        onCancel={() => setConfirm(false)}
        onConfirm={() => {
          setConfirm(false);
          setRemoved(true);
        }}
      />
    </Section>
  );
}

const TOASTS = [
  ['success', CircleCheck],
  ['info', Info],
  ['error', CircleAlert],
] as const;

export function StateSamples() {
  const { t } = useTranslation();
  const [toast, setToast] = useState<ToastKind>('success');
  const [shown, setShown] = useState(false);
  return (
    <Section name="states">
      <OfflineBanner forceOffline />
      <div className={styles.row}>
        {TOASTS.map(([kind, icon]) => (
          <Button
            key={kind}
            variant="secondary"
            icon={icon}
            onClick={() => {
              setToast(kind);
              setShown(true);
            }}
          >
            {t(`styleGuide.actions.${kind}`)}
          </Button>
        ))}
      </div>
      <Toast
        key={toast}
        open={shown}
        kind={toast}
        message={t(`styleGuide.toast.${toast}`)}
        onClose={() => setShown(false)}
      />
      <div className={styles.grid}>
        <Skeleton lines={3} />
        <EmptyState
          icon={Search}
          title={t('styleGuide.empty.title')}
          text={t('styleGuide.empty.text')}
          headingLevel={4}
          action={{ label: t('styleGuide.empty.action'), icon: Search, onClick: nothing }}
        />
      </div>
    </Section>
  );
}

export function TableSamples() {
  const { t } = useTranslation();
  const [rows, setRows] = useState(demoRows.slice(0, 2));
  const { name } = useContext(PanelContext);
  const text = (key: string) => t(`styleGuide.table.${key}`);
  /** Les deux colonnes ont les mêmes tableaux : le nom dit laquelle. */
  const caption = (key: string) => `${text(key)} · ${name.toLowerCase()}`;
  const columns: Column<DemoRow>[] = [
    { id: 'title', header: text('title'), render: (r) => r.title },
    { id: 'place', header: text('place'), render: (r) => r.place },
    { id: 'price', header: text('price'), numeric: true, render: (r) => formatGnf(r.price) },
  ];
  const common = { columns, rowKey: (r: DemoRow) => r.id };
  return (
    <Section name="table">
      <DataTable
        {...common}
        caption={caption('rows')}
        rows={rows}
        hasMore={rows.length < demoRows.length}
        onLoadMore={() => setRows(demoRows)}
      />
      <DataTable {...common} caption={caption('loading')} rows={[]} loading />
      <DataTable {...common} caption={caption('empty')} rows={[]} />
      <DataTable
        {...common}
        caption={caption('error')}
        rows={[]}
        error={text('errorText')}
        onRetry={nothing}
      />
    </Section>
  );
}
