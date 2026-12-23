import { useEffect, useRef } from 'react';

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

/**
 * Comportement clavier d'une fenêtre : focus à l'intérieur et piégé, Échap pour fermer, focus
 * rendu à l'élément d'origine. (`<dialog>.showModal()` n'est pas implémenté par jsdom.)
 */
export function useModal(open: boolean, onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const node = ref.current;
    if (!open || !node) return;
    const opener = document.activeElement as HTMLElement | null;
    const targets = () => [...node.querySelectorAll<HTMLElement>(FOCUSABLE)];
    (node.querySelector<HTMLElement>('[data-autofocus]') ?? targets()[0] ?? node).focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        close.current();
        return;
      }
      if (event.key !== 'Tab') return;
      const list = targets();
      const first = list[0] ?? node;
      const last = list[list.length - 1] ?? node;
      const active = document.activeElement;
      const outside = !node.contains(active);
      if (event.shiftKey ? active === first || outside : active === last || outside) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    };
    // Le reste de la page sort aussi de l'exploration d'un lecteur d'écran (la fenêtre est en
    // portail, hors de ces éléments).
    const background = [...document.body.children].filter(
      (el) => !el.contains(node) && !el.hasAttribute('inert'),
    );
    background.forEach((el) => el.setAttribute('inert', ''));
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = overflow;
      // Avant de rendre le focus : un élément inerte ne le reçoit pas.
      background.forEach((el) => el.removeAttribute('inert'));
      opener?.focus();
    };
  }, [open]);

  return ref;
}
