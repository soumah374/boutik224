import { createContext } from 'react';

/** La colonne (claire ou sombre) qui contient une section : elle rend les noms uniques. */
export const PanelContext = createContext<{ id: string; name: string }>({ id: '', name: '' });
