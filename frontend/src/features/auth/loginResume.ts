/**
 * Où en était la personne sur l'écran de connexion quand elle est allée lire l'aide (FE-042).
 * Le numéro est une donnée personnelle : en mémoire seulement, jamais dans l'adresse ni dans le
 * stockage du navigateur, et oublié à la connexion, à la déconnexion ou après un court délai.
 * Rien d'autre n'est rendu : ni code saisi, ni blocage levé, ni SMS redemandé.
 */
import { countdown } from './countdown';
import type { CodePath } from './verifyBlocks';

/** Le temps de lire l'aide et d'obtenir un code de l'équipe. */
export const RESUME_MS = 10 * 60_000;

export interface LoginResume {
  phone: string;
  /** Écran de saisie d'un code ; absent : écran du numéro. */
  path?: CodePath;
  /** Page demandée avant la connexion. */
  from?: unknown;
}

export interface LoginResumeMemory {
  save(resume: LoginResume): void;
  read(): LoginResume | undefined;
  clear(): void;
}

export function createLoginResume(): LoginResumeMemory {
  let kept: { resume: LoginResume; left: () => number } | undefined;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const clear = () => {
    clearTimeout(timer);
    kept = undefined;
  };
  return {
    clear,
    save(resume) {
      clear();
      kept = { resume, left: countdown(RESUME_MS) };
      timer = setTimeout(clear, RESUME_MS);
    },
    // La veille suspend les minuteurs : l'échéance est aussi relue.
    read() {
      if (kept && kept.left() <= 0) clear();
      return kept?.resume;
    },
  };
}
