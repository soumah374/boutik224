import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { QrCode } from '../../components/ui/QrCode';
import { BRAND_NAME } from '../../config/brand';
import styles from './ShopQr.module.css';

/**
 * La feuille à imprimer : le nom de la vitrine et son QR code, rien d'autre de la page. Invisible à
 * l'écran ; `data-print-sheet` limite la règle d'impression au temps où elle existe.
 */
export function PrintSheet({ name, value }: { name: string; value: string }) {
  const { t } = useTranslation();
  useEffect(() => {
    document.body.setAttribute('data-print-sheet', '');
    return () => document.body.removeAttribute('data-print-sheet');
  }, []);
  return createPortal(
    <div className={styles.sheet} data-sheet aria-hidden="true">
      <p className={styles.sheetName}>{name}</p>
      <QrCode value={value} label={t('qr.label')} />
      <p>{t('qr.sheet')}</p>
      <p>{BRAND_NAME}</p>
    </div>,
    document.body,
  );
}
