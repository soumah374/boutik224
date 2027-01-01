import { Phone, ShieldCheck } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { CircleHelp } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation } from 'react-router-dom';
import { useServices } from '../../app/ServicesContext';
import { PageSkeleton } from '../../components/layout/AppShell';
import { LegalLinks } from '../../components/layout/LegalLinks';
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
  const { loginResume } = useServices();
  const from = (useLocation().state as { from?: unknown } | null)?.from;
  // Retour de l'aide : l'étape quittée. Rien n'est redemandé au serveur.
  const [resumed] = useState(() => loginResume.read());
  useEffect(() => loginResume.clear(), [loginResume]);
  // Numéro et code restent en mémoire : ni URL, ni stockage.
  const [step, setStep] = useState<{ phone: string; path: CodePath } | null>(
    resumed?.path ? { phone: resumed.phone, path: resumed.path } : null,
  );
  /** Saisie de l'étape du numéro, pour la retrouver au retour de l'aide. */
  const draft = useRef(resumed && !resumed.path ? resumed.phone : '');
  /** La réponse de l'aide qui correspond à ce que l'écran affiche. */
  const [trouble, setTrouble] = useState<string>();
  const anchor = trouble ?? (step ? 'code-non-recu' : 'se-connecter');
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

  /** Avant de quitter pour l'aide ou un texte : l'étape est retrouvée au retour. */
  const keepStep = () =>
    loginResume.save({
      phone: step?.phone ?? draft.current,
      ...(step && { path: step.path }),
      from,
    });

  return (
    <main className={styles.page}>
      {/* En haut, loin de ce qu'on touche : en bas, un double toucher y tombait à l'étape
          suivante et quittait la saisie du code. */}
      <div className={styles.top}>
        <LoginSteps current={step ? 'code' : 'phone'} />
        <Link
          className={styles.help}
          to={`/aide#${anchor}`}
          onClick={keepStep}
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
              draft={draft}
              onTrouble={setTrouble}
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
              onTrouble={setTrouble}
              onSwitch={(path) => setStep({ ...step, path })}
              onChangePhone={() => {
                setCameBack(true);
                draft.current = '';
                setStep(null);
              }}
            />
          )}
        </div>
      </div>
      {/* À l'étape du numéro seulement : à celle du code, un toucher de trop la quitterait. */}
      {step === null && <LegalLinks className={styles.legal} onFollow={keepStep} />}
    </main>
  );
}
