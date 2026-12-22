import { StorageUploadError, uploadToStorage } from './uploadToStorage';

class FakeXhr {
  static last: FakeXhr;
  method = '';
  url = '';
  headers: Record<string, string> = {};
  body: FormData | null = null;
  status = 0;
  timeout = 0;
  aborted = false;
  upload: { onprogress: ((e: ProgressEvent) => void) | null } = { onprogress: null };
  onload: (() => void) | null = null;
  onerror: (() => void) | null = null;
  onabort: (() => void) | null = null;
  ontimeout: (() => void) | null = null;
  constructor() {
    FakeXhr.last = this;
  }
  open(method: string, url: string) {
    this.method = method;
    this.url = url;
  }
  setRequestHeader(name: string, value: string) {
    this.headers[name] = value;
  }
  send(body: FormData) {
    this.body = body;
  }
  abort() {
    this.aborted = true;
    this.onabort?.();
  }
  respond(status: number) {
    this.status = status;
    this.onload?.();
  }
}
const factory = () => new FakeXhr() as unknown as XMLHttpRequest;

const upload = {
  url: 'https://s3.example/bucket',
  fields: { key: 'uploads/7/abc', 'Content-Type': 'image/jpeg', policy: 'p' },
};
const photo = new File(['x'], 'photo.jpg', { type: 'image/jpeg' });

describe('uploadToStorage', () => {
  it('envoie un POST multipart : tous les champs dans l’ordre, puis file en dernier, sans Authorization', async () => {
    const done = uploadToStorage(upload, photo, { xhrFactory: factory });
    const xhr = FakeXhr.last;
    xhr.respond(204);
    await done;
    expect(xhr.method).toBe('POST');
    expect(xhr.url).toBe(upload.url);
    expect([...xhr.body!.keys()]).toEqual(['key', 'Content-Type', 'policy', 'file']);
    expect(xhr.body!.get('key')).toBe('uploads/7/abc');
    expect((xhr.body!.get('file') as File).name).toBe('photo.jpg');
    expect(xhr.headers).toEqual({});
  });

  it('rapporte la progression en pourcentage', async () => {
    const seen: number[] = [];
    const done = uploadToStorage(upload, photo, {
      xhrFactory: factory,
      onProgress: (p) => seen.push(p),
    });
    const xhr = FakeXhr.last;
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 25, total: 100 } as ProgressEvent);
    xhr.upload.onprogress?.({ lengthComputable: true, loaded: 100, total: 100 } as ProgressEvent);
    xhr.upload.onprogress?.({ lengthComputable: false, loaded: 5, total: 0 } as ProgressEvent);
    xhr.respond(201);
    await done;
    expect(seen).toEqual([25, 100]);
  });

  it('rejette avec le statut quand le stockage refuse', async () => {
    const done = uploadToStorage(upload, photo, { xhrFactory: factory });
    FakeXhr.last.respond(403);
    await expect(done).rejects.toMatchObject({ kind: 'rejected', status: 403 });
  });

  it('distingue coupure réseau et délai dépassé', async () => {
    const a = uploadToStorage(upload, photo, { xhrFactory: factory });
    FakeXhr.last.onerror?.();
    await expect(a).rejects.toMatchObject({ kind: 'network' });
    const b = uploadToStorage(upload, photo, { xhrFactory: factory, timeoutMs: 5000 });
    expect(FakeXhr.last.timeout).toBe(5000);
    FakeXhr.last.ontimeout?.();
    await expect(b).rejects.toBeInstanceOf(StorageUploadError);
    await expect(b).rejects.toMatchObject({ kind: 'timeout' });
  });

  it('annule via AbortSignal (et refuse de démarrer si déjà annulé)', async () => {
    const controller = new AbortController();
    const done = uploadToStorage(upload, photo, { xhrFactory: factory, signal: controller.signal });
    controller.abort();
    expect(FakeXhr.last.aborted).toBe(true);
    await expect(done).rejects.toMatchObject({ kind: 'aborted' });

    const already = new AbortController();
    already.abort();
    await expect(
      uploadToStorage(upload, photo, { xhrFactory: factory, signal: already.signal }),
    ).rejects.toMatchObject({ kind: 'aborted' });
  });
});
