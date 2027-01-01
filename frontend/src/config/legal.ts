/**
 * Textes juridiques (FE-043) : tout ce que le code ne sait pas se remplit ici et nulle part
 * ailleurs. Une valeur vide s'affiche « à compléter ».
 *
 * `validated` : le texte de cette version a été relu et validé par le responsable. Tant qu'il vaut
 * `false`, la page porte « Projet, non validé » et aucun accord n'est demandé sur ce texte.
 * `version` : « AAAA-MM-JJ », au besoin « .1 » à « .99 ». La même que le réglage `LEGAL_*_VERSION`
 * de l'API. Marche à suivre pour publier : docs/handoffs/FE-043-front.md.
 */
export interface LegalInfo {
  /** Nom de l'éditeur du service. */
  editor: string;
  address: string;
  /** Numéro d'immatriculation. */
  registration: string;
  /** Contact pour les données personnelles. */
  privacyContact: string;
  host: string;
  hostCountry: string;
  /** Âge minimum, écrit en entier (« … ans »). */
  minimumAge: string;
  applicableLaw: string;
  /** Durée de conservation prévue des preuves d'accord. */
  consentRetention: string;
  /** Durée de conservation des copies de sauvegarde. */
  backupRetention: string;
  /** Durée pendant laquelle l'hébergement garde l'adresse IP dans ses journaux. */
  serverLogRetention: string;
  /** Durée de conservation prévue du journal des SMS. */
  smsLogRetention: string;
}

export interface LegalDocumentState {
  version: string;
  validated: boolean;
  /** Toutes les versions publiées, à compléter à chaque publication et jamais raccourci. */
  published: string[];
}

export interface LegalConfig {
  info: LegalInfo;
  documents: {
    terms: LegalDocumentState;
    privacy: LegalDocumentState;
    /** Le texte de la case d'accord à la création d'une vitrine (`shop.present.*`). */
    publicProfile: LegalDocumentState;
  };
}

export type LegalDocumentKey = keyof LegalConfig['documents'];

export const LEGAL: LegalConfig = {
  info: {
    editor: '',
    address: '',
    registration: '',
    privacyContact: '',
    host: '',
    hostCountry: '',
    minimumAge: '',
    applicableLaw: '',
    consentRetention: '',
    backupRetention: '',
    serverLogRetention: '',
    smsLogRetention: '',
  },
  documents: {
    terms: { version: '2027-01-01', validated: false, published: [] },
    privacy: { version: '2027-01-01', validated: false, published: [] },
    publicProfile: { version: '2027-01-01', validated: false, published: [] },
  },
};
