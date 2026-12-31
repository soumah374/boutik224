/**
 * Choix proposés par le formulaire : le référentiel, plus ce que la vitrine détient et qui n'y
 * est plus. Un choix détenu désactivé reste proposé tant qu'il est enregistré ou sélectionné ;
 * retiré puis enregistré, il disparaît : le serveur le refuserait.
 */
import type { Commune, Trade } from './referentialsApi';
import type { Shop } from './shopApi';

type Named = { code: string; name: string };

export interface Held {
  trades: NonNullable<Shop['trade_details']>[number][];
  places: { commune: Named; quartier?: Named }[];
}

export interface Choice extends Named {
  retired: boolean;
}

export interface CommuneChoice extends Choice {
  quartiers: Choice[];
}

export const NOTHING_HELD: Held = { trades: [], places: [] };

export function heldFrom(shop: Shop): Held {
  const { commune, quartier } = shop;
  return {
    // Absent d'une API plus ancienne.
    trades: shop.trade_details ?? [],
    places: commune
      ? [
          {
            commune: { code: commune.code!, name: commune.name! },
            ...(quartier && { quartier }),
          },
        ]
      : [],
  };
}

/** Le premier nommé l'emporte : passer la vitrine la plus récente en tête. */
export const mergeHeld = (latest: Held, earlier: Held): Held => ({
  trades: [...latest.trades, ...earlier.trades],
  places: [...latest.places, ...earlier.places],
});

export function tradeChoices(
  trades: Trade[],
  held: Held,
  saved: string[],
  selected: string[],
): Choice[] {
  const kept = [...new Set([...saved, ...selected])];
  const retired = (code: string) =>
    held.trades.find((trade) => trade.code === code)?.is_active === false;
  const listed = trades.filter((trade) => !retired(trade.code) || kept.includes(trade.code));
  const missing = kept.filter((code) => !trades.some((trade) => trade.code === code));
  const named = (code: string) => held.trades.find((trade) => trade.code === code)?.name;
  return [
    ...listed.map(({ code, name }) => ({ code, name, retired: retired(code) })),
    ...missing.map((code) => ({ code, name: named(code) ?? code, retired: retired(code) })),
  ];
}

/**
 * La vitrine ne dit pas si sa commune et son quartier sont actifs : leur absence du référentiel
 * le dit.
 */
export function communeChoices(
  communes: Commune[],
  held: Held,
  saved: { commune: string; quartier: string },
  selected: { commune: string; quartier: string },
): CommuneChoice[] {
  const wanted = (key: 'commune' | 'quartier', code: string) =>
    code === saved[key] || code === selected[key];
  const choices: CommuneChoice[] = communes.map((commune) => ({
    code: commune.code,
    name: commune.name,
    retired: false,
    quartiers: commune.quartiers.map(({ code, name }) => ({ code, name, retired: false })),
  }));
  for (const place of held.places) {
    let commune = choices.find((item) => item.code === place.commune.code);
    if (!commune) {
      if (!wanted('commune', place.commune.code)) continue;
      commune = { ...place.commune, retired: true, quartiers: [] };
      choices.push(commune);
    }
    const { quartier } = place;
    if (
      quartier &&
      wanted('quartier', quartier.code) &&
      !commune.quartiers.some((item) => item.code === quartier.code)
    ) {
      commune.quartiers.push({ ...quartier, retired: true });
    }
  }
  return choices;
}
