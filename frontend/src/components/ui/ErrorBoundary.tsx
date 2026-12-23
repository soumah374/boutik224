import { Component, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { useOnline } from './useOnline';

interface Props {
  children: ReactNode;
  /** Quand cette valeur change (ex. l'adresse), l'erreur est oubliée. */
  resetKey?: string;
  /**
   * Action de reprise. Par défaut, recharger : `React.lazy` garde en mémoire un chargement
   * échoué, un nouveau rendu ne suffirait pas.
   */
  onReload?: () => void;
}

function Fallback({ onReload }: { onReload: () => void }) {
  const { t } = useTranslation();
  const online = useOnline();
  return (
    <main>
      <p role="alert">{t(online ? 'common.pageError' : 'common.pageOffline')}</p>
      <button type="button" onClick={onReload}>
        {t('common.retry')}
      </button>
    </main>
  );
}

/** Évite l'écran blanc quand un rendu ou le chargement d'une page à la demande échoue. */
export class ErrorBoundary extends Component<Props, { failed: boolean }> {
  override state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  override componentDidUpdate(previous: Props) {
    if (this.state.failed && previous.resetKey !== this.props.resetKey) {
      this.setState({ failed: false });
    }
  }

  override render() {
    if (!this.state.failed) return this.props.children;
    return <Fallback onReload={this.props.onReload ?? (() => window.location.reload())} />;
  }
}
