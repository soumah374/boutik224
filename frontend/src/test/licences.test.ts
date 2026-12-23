import { read } from './sources';

it('les pictogrammes tracés d’après Lucide sont livrés avec la mention de licence ISC', () => {
  const notice = read('public/licences/lucide-ISC.txt');
  expect(notice).toContain('ISC License');
  expect(notice).toContain('Lucide Icons and Contributors');
});
