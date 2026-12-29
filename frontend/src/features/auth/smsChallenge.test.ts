/** Protections de l'identifiant que les écrans ne montrent pas (mutants relevés par la QA). */
import { memoryStorage } from '../../test/render';
import { createSmsChallenges } from './smsChallenge';

const A = '622 12 34 56';
const B = '655 00 00 01';

afterEach(() => vi.restoreAllMocks());

it('ignore la réponse d’une demande partie avant la connexion', () => {
  const storage = memoryStorage();
  const challenges = createSmsChallenges(storage);
  const rank = challenges.begin();
  challenges.clear();
  challenges.save(rank, A, 'ancienne', 300);
  expect(challenges.latest()).toBeUndefined();
  expect(storage.length).toBe(0);
});

it('garde la demande la plus récente quel que soit l’ordre des réponses', () => {
  const challenges = createSmsChallenges(memoryStorage());
  const first = challenges.begin();
  const second = challenges.begin();
  challenges.save(second, B, 'recente', 300);
  challenges.save(first, A, 'ancienne', 300);
  expect(challenges.latest()?.id).toBe('recente');
  challenges.keepOnly(B);
});

it('ne propose plus une demande échue, même si le minuteur dort encore', () => {
  const challenges = createSmsChallenges(memoryStorage());
  challenges.save(challenges.begin(), A, 'x', 300);
  const later = Date.now() + 301_000;
  vi.spyOn(Date, 'now').mockReturnValue(later);
  expect(challenges.pending()).toBeUndefined();
  expect(challenges.latest()?.id).toBe('x');
  challenges.clear();
});

it('n’efface que pour un autre numéro', () => {
  const challenges = createSmsChallenges(memoryStorage());
  challenges.save(challenges.begin(), A, 'x', 300);
  challenges.keepOnly('+224622123456');
  expect(challenges.latest()?.id).toBe('x');
  challenges.keepOnly(B);
  expect(challenges.latest()).toBeUndefined();
});
