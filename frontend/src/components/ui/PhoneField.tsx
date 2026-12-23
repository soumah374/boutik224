import { forwardRef, type ChangeEvent } from 'react';
import { useTranslation } from 'react-i18next';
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
    // Un numéro collé avec son indicatif ne doit pas le répéter.
    onChange(event.target.value.replace(/^\s*(?:\+|00)\s*224[\s.-]*/, ''));
  return (
    <TextField
      {...rest}
      ref={ref}
      type="tel"
      inputMode="tel"
      autoComplete="tel-national"
      prefix={PREFIX}
      prefixLabel={t('ui.phonePrefix')}
      onChange={change}
    />
  );
});
