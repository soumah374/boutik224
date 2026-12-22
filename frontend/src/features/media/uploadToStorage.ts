/**
 * Étape 2 de l'envoi : POST multipart direct vers le stockage (URL présignée).
 * Volontairement hors du client API : pas d'en-tête Authorization (la signature est dans les
 * champs du formulaire) et XHR pour disposer de `upload.onprogress`.
 */
export interface PresignedPost {
  url: string;
  fields: Record<string, string>;
}

export type StorageErrorKind = 'network' | 'timeout' | 'aborted' | 'rejected';

export class StorageUploadError extends Error {
  readonly kind: StorageErrorKind;
  readonly status: number;
  constructor(kind: StorageErrorKind, status = 0) {
    super(`storage_upload_${kind}`);
    this.name = 'StorageUploadError';
    this.kind = kind;
    this.status = status;
  }
}

export interface UploadOptions {
  onProgress?: (percent: number) => void;
  signal?: AbortSignal;
  timeoutMs?: number;
  xhrFactory?: () => XMLHttpRequest;
}

const DEFAULT_TIMEOUT_MS = 120_000;

export function uploadToStorage(
  upload: PresignedPost,
  file: File,
  options: UploadOptions = {},
): Promise<void> {
  const { onProgress, signal } = options;
  return new Promise<void>((resolve, reject) => {
    if (signal?.aborted) return reject(new StorageUploadError('aborted'));
    const xhr = (options.xhrFactory ?? (() => new XMLHttpRequest()))();
    const form = new FormData();
    // Tous les champs signés d'abord, `file` en dernier (exigé par S3).
    for (const [name, value] of Object.entries(upload.fields)) form.append(name, value);
    form.append('file', file, file.name);

    const onAbort = () => xhr.abort();
    signal?.addEventListener('abort', onAbort, { once: true });
    const settle = (error?: StorageUploadError) => {
      signal?.removeEventListener('abort', onAbort);
      if (error) reject(error);
      else resolve();
    };

    xhr.open('POST', upload.url);
    xhr.timeout = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress?.(Math.round((event.loaded / event.total) * 100));
      }
    };
    xhr.onload = () =>
      xhr.status >= 200 && xhr.status < 300
        ? settle()
        : settle(new StorageUploadError('rejected', xhr.status));
    xhr.onerror = () => settle(new StorageUploadError('network'));
    xhr.ontimeout = () => settle(new StorageUploadError('timeout'));
    xhr.onabort = () => settle(new StorageUploadError('aborted'));
    xhr.send(form);
  });
}
