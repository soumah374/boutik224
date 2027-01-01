/**
 * Accueil des nouveaux venus (FE-044). Sur l'appareil, « déjà vu » seulement : ni date, ni
 * identifiant. Rien ne l'efface, la déconnexion comprise.
 */
const KEY = 'boutik224.welcome';

export interface WelcomeMemory {
  /** Faut-il le montrer ? Même réponse jusqu'à `done`. */
  due(): boolean;
  /** Vu, ou sans objet (personne connectée). */
  done(): void;
}

export function createWelcome(storage: Storage | undefined): WelcomeMemory {
  let answer: boolean | undefined;
  /**
   * Note « déjà vu », et dit si c'était la première fois. Stockage refusé ou plein : faux, car un
   * écran dont on ne peut rien retenir reviendrait à chaque ouverture.
   */
  const claim = () => {
    try {
      if (!storage || storage.getItem(KEY) !== null) return false;
      storage.setItem(KEY, '1');
      return true;
    } catch {
      return false;
    }
  };
  return {
    due: () => (answer ??= claim()),
    done() {
      claim();
      answer = false;
    },
  };
}
