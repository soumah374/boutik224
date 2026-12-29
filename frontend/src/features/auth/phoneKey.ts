/** Les 9 derniers chiffres : « 622 12 34 56 » et « +224622123456 » sont le même numéro. */
export const phoneKey = (phone: string) => phone.replace(/\D/g, '').slice(-9);

export const samePhone = (a: string, b: string) => phoneKey(a) === phoneKey(b);
