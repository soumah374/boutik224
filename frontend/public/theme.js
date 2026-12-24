/* global window, document */
/*
 * Pose le thème choisi avant le premier affichage, sans quoi la page clignote. Script externe et
 * non écrit dans la page : une CSP `script-src 'self'` l'autorise. La clé est celle de
 * `src/theme/theme.ts` (le choix du thème n'est pas une donnée personnelle).
 */
(function () {
  try {
    var choice = window.localStorage.getItem('boutik224.theme');
    if (choice === 'light' || choice === 'dark') {
      document.documentElement.setAttribute('data-theme', choice);
    }
  } catch {
    // Stockage refusé : on suit le réglage du système.
  }
})();
