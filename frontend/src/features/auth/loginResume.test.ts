/** FE-042 : ce que la connexion retient le temps d'aller lire l'aide. En mémoire seulement. */
import { createLoginResume, RESUME_MS } from './loginResume';

const left = { phone: '622123456', path: 'sms' as const };

afterEach(() => vi.useRealTimers());

it('rend ce qui a été retenu, puis l’oublie à la demande', () => {
  const resume = createLoginResume();
  expect(resume.read()).toBeUndefined();
  resume.save(left);
  expect(resume.read()).toEqual(left);
  resume.clear();
  expect(resume.read()).toBeUndefined();
});

it('l’efface de lui-même après un court délai', () => {
  vi.useFakeTimers();
  const resume = createLoginResume();
  resume.save(left);
  vi.advanceTimersByTime(RESUME_MS - 1000);
  expect(resume.read()).toEqual(left);
  vi.advanceTimersByTime(1000);
  expect(resume.read()).toBeUndefined();
  expect(RESUME_MS).toBeLessThanOrEqual(10 * 60_000);
});

it('l’oublie même si la veille a suspendu le minuteur', () => {
  vi.useFakeTimers();
  const resume = createLoginResume();
  resume.save(left);
  vi.setSystemTime(Date.now() + RESUME_MS);
  expect(resume.read()).toBeUndefined();
});
