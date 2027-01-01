/** Ordre choisi dans une liste, avant son enregistrement ; le focus suit l'élément déplacé. */
import { useLayoutEffect, useRef, useState } from 'react';

export type Direction = 'up' | 'down';

/** L'ordre choisi, appliqué à la liste du moment : ajouts à la fin, retraits ignorés. */
function arrange<T extends { id: number }>(items: T[], order: number[] | null): T[] {
  if (!order) return items;
  const chosen = order.flatMap((id) => items.find((item) => item.id === id) ?? []);
  return [...chosen, ...items.filter(({ id }) => !order.includes(id))];
}

/** `frozen` : l'ordre ne peut plus changer, celui du serveur est montré. */
export function useReorder<T extends { id: number }>(items: T[], frozen: boolean) {
  const [order, setOrder] = useState<number[] | null>(null);
  const moved = useRef<{ id: number; direction: Direction } | null>(null);
  const list = useRef<HTMLUListElement>(null);
  const shown = frozen ? items : arrange(items, order);
  const dirty = shown.some((item, index) => item.id !== items[index]?.id);

  // La photo déplacée emporte le focus ; arrivée au bout, il passe à l'autre bouton.
  useLayoutEffect(() => {
    if (!moved.current) return;
    const { id, direction } = moved.current;
    moved.current = null;
    const find = (to: Direction) =>
      list.current?.querySelector<HTMLButtonElement>(`[data-move="${id}-${to}"]`);
    const same = find(direction);
    (same?.disabled ? find(direction === 'up' ? 'down' : 'up') : same)?.focus();
  }, [order]);

  /** Déplace d'un rang ; rend la nouvelle position, à annoncer. */
  const move = (id: number, direction: Direction) => {
    const ids = shown.map((item) => item.id);
    const from = ids.indexOf(id);
    const to = from + (direction === 'up' ? -1 : 1);
    ids.splice(to, 0, ...ids.splice(from, 1));
    moved.current = { id, direction };
    setOrder(ids);
    return { n: to + 1, count: ids.length };
  };

  return { shown, dirty, list, move, clear: () => setOrder(null) };
}
