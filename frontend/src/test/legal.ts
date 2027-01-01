/** État des textes pour un test, sans dépendre de ce que le fichier livré dit aujourd'hui. */
import { LEGAL, type LegalConfig } from '../config/legal';

const shipped = structuredClone(LEGAL) as LegalConfig;

/** Valeurs manifestement factices. */
const FAKE_INFO = Object.fromEntries(
  Object.keys(shipped.info).map((key) => [key, `exemple ${key}`]),
) as unknown as LegalConfig['info'];

export const VERSION = '2027-01-01';

function set(validated: boolean, info: LegalConfig['info']) {
  Object.assign(LEGAL.info, info);
  for (const document of Object.values(LEGAL.documents)) {
    Object.assign(document, { version: VERSION, validated });
  }
}

export const asDraft = () =>
  set(
    false,
    Object.fromEntries(
      Object.keys(shipped.info).map((k) => [k, '']),
    ) as unknown as LegalConfig['info'],
  );
export const asValidated = () => set(true, FAKE_INFO);

afterEach(() => {
  Object.assign(LEGAL.info, shipped.info);
  for (const key of Object.keys(shipped.documents) as (keyof LegalConfig['documents'])[]) {
    Object.assign(LEGAL.documents[key], shipped.documents[key]);
  }
});
