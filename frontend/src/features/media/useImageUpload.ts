/**
 * Machine à états de l'envoi d'une image : préparation → URL présignée → stockage →
 * confirmation → miniatures. Chaque étape échouée peut être relancée sans refaire les
 * précédentes ; une URL expirée est redemandée ; tout s'arrête au démontage ou à l'annulation.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, messageFor, needsReconnect } from '../../api/errors';
import { useServices } from '../../app/ServicesContext';
import { compressImage } from './compressImage';
import {
  completeMedia,
  fetchMedia,
  requestUploadUrl,
  type Media,
  type UploadGrant,
} from './mediaApi';
import { StorageUploadError, uploadToStorage } from './uploadToStorage';
import { validateImage } from './validateImage';

export type UploadStep = 'validate' | 'prepare' | 'request' | 'upload' | 'complete' | 'process';

export interface UploadTiming {
  /** Attentes entre deux confirmations quand le fichier n'est pas encore visible (409). */
  completeRetryDelaysMs: number[];
  /** Intervalle d'interrogation croissant ; le dernier est répété (plafond). */
  pollDelaysMs: number[];
  /** Abandon de l'attente des miniatures. */
  pollTimeoutMs: number;
}

export const DEFAULT_TIMING: UploadTiming = {
  completeRetryDelaysMs: [1000, 2000, 3000],
  pollDelaysMs: [1000, 1500, 2250, 3400, 5000],
  pollTimeoutMs: 90_000,
};

export interface ImageUploadOptions {
  timing?: Partial<UploadTiming>;
  compress?: (file: File) => Promise<File>;
  uploader?: typeof uploadToStorage;
  /** Horloge (ms) servant à détecter l'expiration de l'URL présignée. */
  now?: () => number;
}

export type FailureKind =
  | 'empty'
  | 'type'
  | 'heic'
  | 'size'
  | 'not_professional'
  | 'file_too_large'
  | 'invalid_image'
  | 'upload_missing'
  | 'storage'
  | 'processing_failed'
  | 'processing_timeout'
  | 'api';

export interface UploadFailure {
  step: UploadStep;
  kind: FailureKind;
  message: string;
  /** Faux quand réessayer ne servirait à rien : il faut une autre photo. */
  retryable: boolean;
  /** Session perdue : « Réessayer » mène à la connexion (voir `needsReconnect`). */
  reconnect?: boolean;
}

export type UploadState =
  | { phase: 'idle' }
  | { phase: 'running'; step: UploadStep; progress: number | null }
  | { phase: 'error'; failure: UploadFailure }
  | { phase: 'ready'; media: Media };

class Cancelled extends Error {}
class StepFailure extends Error {
  constructor(
    readonly kind: FailureKind,
    readonly retryable: boolean,
    readonly apiMessage?: string,
    readonly reconnect = false,
  ) {
    super(kind);
  }
}

const STEP_ORDER: UploadStep[] = ['prepare', 'request', 'upload', 'complete', 'process'];
/** Marge pour ne pas partir avec une URL qui expire en cours d'envoi. */
const EXPIRY_MARGIN_MS = 5000;

interface Context {
  file: File;
  prepared?: File;
  grant?: { value: UploadGrant; at: number };
  /** Retour à l'étape « complete » depuis un échec de traitement. */
}

function wait(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener(
      'abort',
      () => {
        clearTimeout(timer);
        resolve();
      },
      { once: true },
    );
  });
}

function classifyApiError(error: unknown): StepFailure {
  if (error instanceof ApiError) {
    if (error.code === 'not_professional') return new StepFailure('not_professional', false);
    if (error.code === 'file_too_large') return new StepFailure('file_too_large', false);
    if (error.code === 'invalid_image') return new StepFailure('invalid_image', false);
    if (error.code === 'upload_missing') return new StepFailure('upload_missing', true);
    const transient =
      error.status === 0 || error.status === 409 || error.status === 429 || error.status >= 500;
    const reconnect = needsReconnect(error);
    return new StepFailure('api', transient || reconnect, messageFor(error), reconnect);
  }
  return new StepFailure('api', true, messageFor(error));
}

export function useImageUpload(options: ImageUploadOptions = {}) {
  const { api } = useServices();
  const { t } = useTranslation();
  const [state, setState] = useState<UploadState>({ phase: 'idle' });
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const context = useRef<Context | null>(null);
  const controller = useRef<AbortController | null>(null);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      controller.current?.abort();
    };
  }, []);

  const execute = useCallback(
    async (from: UploadStep) => {
      const ctx = context.current;
      if (!ctx) return;
      controller.current?.abort();
      const run = new AbortController();
      controller.current = run;
      const { signal } = run;
      const opts = optionsRef.current;
      const timing = { ...DEFAULT_TIMING, ...opts.timing };
      const now = opts.now ?? Date.now;
      const guard = () => {
        if (signal.aborted || !mounted.current) throw new Cancelled();
      };
      const show = (step: UploadStep, progress: number | null = null) => {
        guard();
        setState({ phase: 'running', step, progress });
      };

      const grantExpired = () =>
        !ctx.grant || now() - ctx.grant.at >= ctx.grant.value.expires_in * 1000 - EXPIRY_MARGIN_MS;
      const requestGrant = async () => {
        show('request');
        const file = ctx.prepared ?? ctx.file;
        const value = await requestUploadUrl(api, { contentType: file.type, size: file.size });
        guard();
        ctx.grant = { value, at: now() };
      };

      const stepPrepare = async () => {
        show('prepare');
        ctx.prepared = await (opts.compress ?? compressImage)(ctx.file);
        guard();
      };

      const stepUpload = async () => {
        const file = ctx.prepared ?? ctx.file;
        const upload = opts.uploader ?? uploadToStorage;
        let renewed = false;
        for (;;) {
          if (grantExpired()) await requestGrant();
          show('upload', 0);
          try {
            await upload(ctx.grant!.value.upload, file, {
              signal,
              onProgress: (percent) => {
                if (!signal.aborted && mounted.current) {
                  setState({ phase: 'running', step: 'upload', progress: percent });
                }
              },
            });
            return;
          } catch (error) {
            if (!(error instanceof StorageUploadError) || error.kind === 'aborted') {
              throw new Cancelled();
            }
            // 403 : signature expirée ou refusée → une nouvelle URL, une seule fois d'office.
            if (error.kind === 'rejected' && error.status === 403 && !renewed) {
              renewed = true;
              ctx.grant = undefined;
              continue;
            }
            throw new StepFailure('storage', true);
          }
        }
      };

      const stepComplete = async () => {
        show('complete');
        const { completeRetryDelaysMs } = timing;
        for (let attempt = 0; ; attempt++) {
          try {
            await completeMedia(api, ctx.grant!.value.media_id);
            guard();
            return;
          } catch (error) {
            if (error instanceof Cancelled) throw error;
            const failure = classifyApiError(error);
            if (failure.kind !== 'upload_missing' || attempt >= completeRetryDelaysMs.length) {
              throw failure;
            }
            await wait(completeRetryDelaysMs[attempt] ?? 0, signal);
            guard();
          }
        }
      };

      const stepProcess = async (): Promise<Media> => {
        show('process');
        const deadline = Date.now() + timing.pollTimeoutMs;
        const delays = timing.pollDelaysMs.length > 0 ? timing.pollDelaysMs : [1000];
        for (let i = 0; ; i++) {
          try {
            const media = await fetchMedia(api, ctx.grant!.value.media_id);
            guard();
            if (media.status === 'ready') return media;
            if (media.status === 'failed' || media.status === 'deleted') {
              throw new StepFailure('processing_failed', true);
            }
          } catch (error) {
            if (error instanceof Cancelled || error instanceof StepFailure) throw error;
            const failure = classifyApiError(error);
            const passing =
              error instanceof ApiError &&
              !error.reconnect &&
              (error.status === 0 || error.status >= 500);
            if (!passing) throw failure;
          }
          if (Date.now() >= deadline) throw new StepFailure('processing_timeout', true);
          await wait(delays[Math.min(i, delays.length - 1)] ?? 1000, signal);
          guard();
        }
      };

      let step: UploadStep = from;
      try {
        for (const current of STEP_ORDER.slice(STEP_ORDER.indexOf(from))) {
          step = current;
          if (current === 'prepare') await stepPrepare();
          else if (current === 'request') {
            if (grantExpired()) await requestGrant();
          } else if (current === 'upload') await stepUpload();
          else if (current === 'complete') await stepComplete();
          else {
            const media = await stepProcess();
            guard();
            setState({ phase: 'ready', media });
          }
        }
      } catch (error) {
        if (error instanceof Cancelled || signal.aborted || !mounted.current) return;
        const failure = error instanceof StepFailure ? error : classifyApiError(error);
        // `request` se produit aussi à l'intérieur de `upload` : l'étape fautive est la dernière affichée.
        const failedStep = failure.kind === 'processing_failed' ? 'process' : step;
        setState({
          phase: 'error',
          failure: {
            step: failedStep,
            kind: failure.kind,
            retryable: failure.retryable,
            reconnect: failure.reconnect,
            message: failure.apiMessage ?? t(`media.errors.${failure.kind}`),
          },
        });
      }
    },
    [api, t],
  );

  const start = useCallback(
    (file: File) => {
      controller.current?.abort();
      context.current = { file };
      const check = validateImage(file);
      if (!check.ok) {
        setState({
          phase: 'error',
          failure: {
            step: 'validate',
            kind: check.reason,
            retryable: false,
            message: t(`media.errors.${check.reason}`),
          },
        });
        return;
      }
      void execute('prepare');
    },
    [execute, t],
  );

  const retry = useCallback(() => {
    if (state.phase !== 'error' || !state.failure.retryable) return;
    const { step, kind } = state.failure;
    // Un traitement en échec se relance par une nouvelle confirmation (idempotente côté serveur).
    void execute(kind === 'processing_failed' ? 'complete' : step);
  }, [execute, state]);

  const reset = useCallback(() => {
    controller.current?.abort();
    context.current = null;
    setState({ phase: 'idle' });
  }, []);

  return { state, start, retry, cancel: reset, reset };
}
