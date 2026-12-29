import { act } from '@testing-library/react';

/** Les deux horloges de la page, sous contrôle : murale (`Date.now`) et monotone. */
export function fakeClocks() {
  let wall = 1_800_000_000_000;
  let monotonic = 1_000;
  vi.spyOn(Date, 'now').mockImplementation(() => wall);
  vi.spyOn(performance, 'now').mockImplementation(() => monotonic);
  return {
    now: () => wall,
    /** Le temps passe : les deux horloges avancent. */
    advance(ms: number) {
      wall += ms;
      monotonic += ms;
    },
    /** Heure réglée, ou veille : l'horloge murale seule bouge. */
    shiftWall(ms: number) {
      wall += ms;
    },
  };
}

/** Les deux horloges sautent en avant (les minuteurs restent réels) ; à défaire avec `vi.restoreAllMocks`. */
export function skipSeconds(seconds: number) {
  const wall = Date.now.bind(Date);
  const monotonic = performance.now.bind(performance);
  vi.spyOn(Date, 'now').mockImplementation(() => wall() + seconds * 1000);
  vi.spyOn(performance, 'now').mockImplementation(() => monotonic() + seconds * 1000);
  act(() => void document.dispatchEvent(new Event('visibilitychange')));
}
