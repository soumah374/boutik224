// Un double clic enverrait le formulaire deux fois : le navigateur n'afficherait que la seconde
// réponse (« déjà envoyé ») et le code serait perdu. On désactive le bouton au premier envoi.
(function () {
  var form = document.getElementById("generate-otp-form");
  if (!form) {
    return;
  }
  form.addEventListener("submit", function () {
    form.querySelector('input[type="submit"]').disabled = true;
  });
})();
