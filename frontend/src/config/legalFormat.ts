/** Fautes de la configuration des textes. Appelé par le test seulement. */
import type { LegalConfig } from './legal';

// Même format que l'API (`legal_version_key`), dates impossibles exclues.
const VERSION = /^\d{4}-\d{2}-\d{2}(\.[1-9]\d?)?$/;

const badVersion = (version: string) => {
  const day = version.slice(0, 10);
  const date = new Date(`${day}T00:00:00Z`);
  return !VERSION.test(version) || Number.isNaN(+date) || !date.toISOString().startsWith(day);
};

export function legalProblems({ info, documents }: LegalConfig): string[] {
  const problems: string[] = [];
  const entries = Object.entries(documents);
  for (const [name, { version }] of entries) {
    if (badVersion(version)) problems.push(`${name} : version « ${version} »`);
  }
  if (documents.terms.validated !== documents.privacy.validated) {
    problems.push('conditions et confidentialité se valident ensemble');
  }
  if (entries.some(([, document]) => document.validated)) {
    for (const [key, value] of Object.entries(info)) {
      if (!value.trim()) problems.push(`info.${key} manque : aucun texte ne peut être validé`);
    }
  }
  return problems;
}
