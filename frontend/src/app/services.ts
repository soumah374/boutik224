import { createApiClient, type ApiClient } from '../api/client';
import { createTokenStore, type TokenStore } from '../api/tokens';
import { createLoginResume, type LoginResumeMemory } from '../features/auth/loginResume';
import { createSmsChallenges, type SmsChallenges } from '../features/auth/smsChallenge';
import { createSmsGuard, type SmsGuard } from '../features/auth/smsGuard';
import type { Postponed } from '../features/legal/postpone';
import { createVerifyBlocks, type VerifyBlocks } from '../features/auth/verifyBlocks';
import { purgeShops } from '../features/shop-public/shopCache';
import { createWelcome, type WelcomeMemory } from '../features/welcome/welcomeMemory';

/** Petit magasin observable (booléen) compatible avec useSyncExternalStore. */
export interface Flag {
  get(): boolean;
  set(value: boolean): void;
  subscribe(listener: () => void): () => void;
}

function createFlag(): Flag {
  let value = false;
  const listeners = new Set<() => void>();
  return {
    get: () => value,
    set(next) {
      if (next === value) return;
      value = next;
      listeners.forEach((l) => l());
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export interface Services {
  api: ApiClient;
  tokens: TokenStore;
  /** Vrai quand le serveur a refusé définitivement la session (sert à afficher un message). */
  sessionExpired: Flag;
  /** Vrai pendant qu'un départ volontaire mène à l'accueil (déconnexion, compte supprimé). */
  leaving: Flag;
  storage: Storage | undefined;
  /** Numéros dont la vérification du code est bloquée (429). */
  verifyBlocks: VerifyBlocks;
  /** Dernière demande de SMS, dont l'identifiant accompagne le code. */
  smsChallenges: SmsChallenges;
  /** Étape de connexion quittée pour l'aide. */
  loginResume: LoginResumeMemory;
  /** La seule porte vers une demande de SMS. */
  smsGuard: SmsGuard;
  /** Accueil des nouveaux venus : déjà vu sur cet appareil ? */
  welcome: WelcomeMemory;
  /** Demande d'accord remise à plus tard, faute de pouvoir montrer le texte (FE-043). */
  consentPostponed: Postponed;
}

export interface ServicesOptions {
  baseUrl?: string;
  storage?: Storage;
  /** Stockage limité à l'onglet (`sessionStorage`). */
  tabStorage?: Storage;
  timeoutMs?: number;
  /** Attente entre deux tentatives (remplacée par les tests). */
  sleep?: (ms: number) => Promise<void>;
}

export function createServices(options: ServicesOptions = {}): Services {
  const storage = options.storage ?? safeLocalStorage();
  // La durée de conservation vaut même si aucune vitrine n'est rouverte.
  purgeShops(storage);
  const tokens = createTokenStore(storage);
  const sessionExpired = createFlag();
  const tabStorage = options.tabStorage ?? safeSessionStorage();
  const smsChallenges = createSmsChallenges(tabStorage);
  const smsGuard = createSmsGuard(tabStorage);
  const api = createApiClient({
    baseUrl: options.baseUrl ?? import.meta.env.VITE_API_BASE_URL ?? '',
    tokens,
    onSessionExpired: () => sessionExpired.set(true),
    ...(options.timeoutMs !== undefined && { timeoutMs: options.timeoutMs }),
    ...(options.sleep && { sleep: options.sleep }),
  });
  const welcome = createWelcome(storage);
  // Une personne connectée connaît l'application : jamais d'accueil pour elle, même déconnectée.
  if (tokens.hasSession()) welcome.done();
  const loginResume = createLoginResume();
  // Connexion ou fin de session : le numéro retenu pour l'aide ne sert plus.
  tokens.subscribe(() => loginResume.clear());
  const consentPostponed: Postponed = {};
  tokens.subscribe(() => delete consentPostponed.key);
  // Connecté, ici ou dans un autre onglet : la première connexion a annulé les codes en attente.
  tokens.subscribe(() => {
    if (!tokens.hasSession()) return;
    welcome.done();
    smsChallenges.clear();
    smsGuard.clear();
  });
  return {
    api,
    tokens,
    sessionExpired,
    leaving: createFlag(),
    storage,
    verifyBlocks: createVerifyBlocks(),
    smsChallenges,
    loginResume,
    smsGuard,
    welcome,
    consentPostponed,
  };
}

function safeSessionStorage(): Storage | undefined {
  try {
    return window.sessionStorage;
  } catch {
    return undefined;
  }
}

function safeLocalStorage(): Storage | undefined {
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}
