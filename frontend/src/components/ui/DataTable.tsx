import { ChevronDown } from 'lucide-react';
import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { cx } from './cx';
import styles from './DataTable.module.css';
import { FieldMessage } from './FieldMessage';
import { RetryButton } from './RetryButton';
import { Skeleton } from './Skeleton';

export interface Column<Row> {
  id: string;
  header: string;
  render: (row: Row) => ReactNode;
  numeric?: boolean;
}

interface Props<Row> {
  caption: string;
  columns: Column<Row>[];
  rows: Row[];
  rowKey: (row: Row) => string | number;
  loading?: boolean;
  error?: string;
  /** Erreur d'origine : dit si « Réessayer » peut aboutir ou s'il faut se reconnecter. */
  cause?: unknown;
  onRetry?: () => void;
  hasMore?: boolean;
  loadingMore?: boolean;
  onLoadMore?: () => void;
}

/** Tableau du back-office : défile dans sa zone (au clavier aussi), « Charger plus » en bas. */
export function DataTable<Row>({
  caption,
  columns,
  rows,
  rowKey,
  loading,
  error,
  cause,
  onRetry,
  hasMore,
  loadingMore,
  onLoadMore,
}: Props<Row>) {
  const { t } = useTranslation();
  const errorId = useId();
  return (
    <div className={styles.wrapper}>
      {/* Zone défilante : focalisable pour être parcourue au clavier. */}
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
      <div role="region" aria-label={caption} tabIndex={0} className={styles.scroll}>
        <table className={styles.table}>
          <caption className={styles.caption}>{caption}</caption>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.id} scope="col" className={cx(c.numeric && styles.numeric)}>
                  {c.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={rowKey(row)}>
                {columns.map((c) => (
                  <td key={c.id} className={cx(c.numeric && styles.numeric)}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {loading && <Skeleton lines={3} />}
      {error && (
        <div role="alert">
          <FieldMessage id={errorId} error={error} announce={false} />
        </div>
      )}
      {error && onRetry && <RetryButton error={cause} onRetry={onRetry} />}
      {!loading && !error && rows.length === 0 && <p>{t('ui.table.empty')}</p>}
      {hasMore && onLoadMore && (
        <Button
          variant="secondary"
          icon={ChevronDown}
          loading={loadingMore}
          loadingLabel={t('ui.loadingMore')}
          onClick={onLoadMore}
        >
          {t('ui.loadMore')}
        </Button>
      )}
    </div>
  );
}
