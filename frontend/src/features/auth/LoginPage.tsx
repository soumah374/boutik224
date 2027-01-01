import { Phone, ShieldCheck } from 'lucide-react';
import { useRef, useState } from 'react';
import { CircleHelp } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { PageSkeleton } from '../../components/layout/AppShell';
import { Redirect } from '../../components/layout/Redirect';
import { Motif } from '../../components/ui/Motif';
import { useStillOnPage } from '../../lib/useStillOnPage';
import { useLoginDestination } from './authApi';
import { CodeStep } from './CodeStep';
import { LateRequests, type LateRequest } from './LateRequests';
import styles from './Login.module.css';
import { LoginSteps } from './LoginSteps';
import { PhoneStep } from './PhoneStep';
import { useSession } from './useSession';
import type { CodePath } from './verifyBlocks';

export default function LoginPage() {
  const { t } = useTranslation();
  const { isAuthenticated, sessionExpired } = useSession();
  const destination = useLoginDestination();
  const stillOnPage = useStillOnPage();
  // Numéro et code restent en mémoire : ni URL, ni stockage.
  const [step, setStep] = useState<{ phone: string; path: CodePath } | null>(null);
  const [cameBack, setCameBack] = useState(false);
  const [late, setLate] = useState<LateRequest[]>([]);
  const lastLateId = useRef(0);

  const leavePending = (phone: string) => {
    const id = ++lastLateId.current;
    setLate((list) => [...list, { id, phone, outcome: 'pending' }]);
    return id;
  };
  const settleLate = (id: number, outcome: LateRequest['outcome']) =>
    setLate((list) => list.map((item) => (item.id === id ? { ...item, outcome } : item)));

  // Une personne connectée ne reste jamais devant le formulaire ; si elle a déjà demandé une
  // autre page, encore en chargement, elle n'en est pas détournée.
  if (isAuthenticated) {
    return stillOnPage() ? <Redirect to={destination} replace /> : <PageSkeleton />;
  }

  return (
    <main className={styles.page}>
      {/* En haut, loin de ce qu'on touche : en bas, un double toucher y tombait à l'étape
          suivante et quittait la saisie du code. */}
      <div className={styles.top}>
        <LoginSteps current={step ? 'code' : 'phone'} />
        <Link
          className={styles.help}
          to={`/aide#${step ? 'code-non-recu' : 'se-connecter'}`}
          aria-label={t('help.fromLogin')}
        >
          <CircleHelp size={22} />
          {t('help.short')}
        </Link>
      </div>
      <div className={styles.card}>
        <Motif />
        <div className={styles.content}>
          <span className={styles.icon}>
            {step ? <ShieldCheck size={26} /> : <Phone size={26} />}
          </span>
          <h1 className={styles.title}>{t(step ? 'auth.code.title' : 'auth.title')}</h1>
          {sessionExpired && <p role="status">{t('auth.sessionExpired')}</p>}
          <LateRequests requests={late} current={step?.phone} />
          {step === null ? (
            <PhoneStep
              focusOnMount={cameBack}
              onLeavePending={leavePending}
              onLateSettled={settleLate}
              onSent={(phone) => {
                // Un nouvel envoi abouti pour ce numéro rend les anciens avertissements sans objet.
                setLate((list) => list.filter((item) => item.phone !== phone));
                setStep({ phone, path: 'sms' });
              }}
              onResume={(phone) => setStep({ phone, path: 'sms' })}
              onTeamCode={(phone) => setStep({ phone, path: 'team' })}
            />
          ) : (
            <CodeStep
              key={step.path}
              {...step}
              onSwitch={(path) => setStep({ ...step, path })}
              onChangePhone={() => {
                setCameBack(true);
                setStep(null);
              }}
            />
          )}
        </div>
      </div>
    </main>
  );
}
