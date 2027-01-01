import { memoryStorage } from '../../test/render';
import { createWelcome } from './welcomeMemory';

it('même réponse jusqu’à « vu » : le double rendu du mode strict ne la perd pas', () => {
  const welcome = createWelcome(memoryStorage());
  expect([welcome.due(), welcome.due()]).toEqual([true, true]);
  welcome.done();
  expect(welcome.due()).toBe(false);
});

it('sans stockage, jamais dû', () => {
  expect(createWelcome(undefined).due()).toBe(false);
});
