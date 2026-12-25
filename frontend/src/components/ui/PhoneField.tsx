import { forwardRef, type ChangeEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { isForeign, stripPrefix } from '../../lib/phone';
import { TextField, type TextFieldProps } from './TextField';

const PREFIX = '+224';

type Props = Omit<TextFieldProps, 'value' | 'onChange' | 'prefix' | 'prefixLabel' | 'type'> & {
  value: string;
  /** Numéro national, sans l'indicatif. */
  onChange: (value: string) => void;
};

export const PhoneField = forwardRef<HTMLInputElement, Props>(function PhoneField(
  { onChange, ...rest },
  ref,
) {
  const { t } = useTranslation();
  const change = (event: ChangeEvent<HTMLInputElement>) =>
    // Un numéro collé ou tapé avec son indicatif ne doit pas le répéter.
    // Champ encore vide : l'indicatif vient d'être retiré, son séparateur le suit. Ailleurs, on ne
    // touche à rien : réécrire la saisie enverrait le curseur à la fin.
    onChange(
      stripPrefix(rest.value ? event.target.value : event.target.value.replace(/^[\s.)-]+/, '')),
    );
  // « +224 | +33… » se contredirait : l'indicatif s'efface devant un numéro étranger.
  const foreign = isForeign(rest.value);
  return (
    <TextField
      {...rest}
      ref={ref}
      type="tel"
      inputMode="tel"
      autoComplete="tel-national"
      {...(!foreign && { prefix: PREFIX, prefixLabel: t('ui.phonePrefix') })}
      onChange={change}
    />
  );
});
