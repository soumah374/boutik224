import { read } from '../test/sources';
import { demoArtisans } from './artisans';

interface Area {
  code: string;
  name: string;
}
const communes = JSON.parse(read('../backend/apps/referentials/data/communes.json')) as (Area & {
  quartiers: Area[];
})[];

/** Commune (et quartier précis) que désigne un nom affiché. */
const commune = (code: string) => communes.find((c) => c.code === code)!;

it.each(demoArtisans)(
  '$name : quartier, commune et libellés conformes au référentiel',
  ({ commune: code, quartier, place, address }) => {
    const { name, quartiers } = commune(code);
    const district = quartiers.find((q) => q.code === quartier);
    expect(district).toBeDefined();
    expect([name, district!.name]).toContain(place);
    // « quartier, commune », ou la commune seule : jamais un quartier rattaché à une autre.
    expect([name, `${district!.name}, ${name}`]).toContain(address);
  },
);
