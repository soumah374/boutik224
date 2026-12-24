import { read } from '../test/sources';

const production = JSON.parse(read('src/i18n/fr.json')) as Record<string, Record<string, unknown>>;

// `fr.json` part entier dans le paquet de production : les textes de la démonstration vivent
// dans `src/demo/`. e2e/home.spec.ts le vérifie aussi sur les fichiers construits.
it('aucun texte de démonstration dans les textes livrés en production', () => {
  expect(production.nav).not.toHaveProperty('components');
  expect(production.publicShop).not.toHaveProperty('fictitious');
  expect(production.publicShop).not.toHaveProperty('fictitiousPhone');
});
