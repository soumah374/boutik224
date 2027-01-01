/**
 * Fautes de saisie des coordonnées, une ligne par faute, le champ en tête. Appelé par le test
 * seulement : l'application n'embarque pas ce contrôle.
 */
import type { ContactConfig, ContactHours } from './contact';

const PHONE = /^\+224[36]\d{8}$/;
const MOBILE = /^\+2246\d{8}$/;
const EMAIL = /^[^\s@]+@[^\s@.]+(\.[^\s@.]+)*\.[^\s@.]{2,}$/;
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const DAYS: string[] = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

const day = (name: string) => DAYS.indexOf(name);

function badSlot({ from, to, open, close }: ContactHours): boolean {
  const days = day(from) >= 0 && day(to) >= day(from);
  return !days || !TIME.test(open) || !TIME.test(close) || open >= close;
}

const overlap = (a: ContactHours, b: ContactHours) =>
  day(a.from) <= day(b.to) && day(b.from) <= day(a.to) && a.open < b.close && b.open < a.close;

export function contactProblems({ whatsapp, phone, email, hours }: ContactConfig): string[] {
  const problems: string[] = [];
  if (whatsapp && !MOBILE.test(whatsapp)) problems.push(`whatsapp : « ${whatsapp} »`);
  if (phone && !PHONE.test(phone)) problems.push(`phone : « ${phone} »`);
  if (email && !EMAIL.test(email)) problems.push(`email : « ${email} »`);
  hours.forEach((slot, index) => {
    if (badSlot(slot)) problems.push(`hours[${index}] : plage mal écrite`);
    else if (hours.slice(0, index).some((other) => overlap(other, slot))) {
      problems.push(`hours[${index}] : chevauche une autre plage`);
    }
  });
  return problems;
}
