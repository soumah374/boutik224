import { Clock, Phone, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, type ButtonVariant } from '../../components/ui/Button';
import { OtpInput } from '../../components/ui/OtpInput';
import { PhoneField } from '../../components/ui/PhoneField';
import { RatingInput } from '../../components/ui/RatingInput';
import { TextField } from '../../components/ui/TextField';
import { DEMO_PHONE } from '../../demo/data';
import { Section } from './Section';
import styles from './StylePage.module.css';

const BUTTONS = [
  ['primary', 'publish', Plus],
  ['secondary', 'call', Phone],
  ['quiet', 'back', Clock],
  ['danger', 'delete', Trash2],
] as const satisfies readonly (readonly [ButtonVariant, string, unknown])[];

export function ButtonSamples() {
  const { t } = useTranslation();
  return (
    <Section name="buttons">
      {BUTTONS.map(([variant, key, icon]) => (
        <div key={variant} className={styles.row}>
          <Button variant={variant} icon={icon}>
            {t(`styleGuide.actions.${key}`)}
          </Button>
          <Button variant={variant} icon={icon} disabled>
            {t('styleGuide.states.disabled')}
          </Button>
          <Button
            variant={variant}
            icon={icon}
            loading
            loadingLabel={t('styleGuide.states.loading')}
          >
            {t(`styleGuide.actions.${key}`)}
          </Button>
        </div>
      ))}
    </Section>
  );
}

export function FieldSamples() {
  const { t } = useTranslation();
  const [phone, setPhone] = useState('');
  const [code, setCode] = useState('');
  const [note, setNote] = useState<number | null>(3);
  const text = (key: string) => t(`styleGuide.fields.${key}`);
  const nothing = () => undefined;
  return (
    <Section name="fields">
      <div className={styles.grid}>
        <TextField label={text('name')} hint={text('nameHint')} />
        <TextField label={text('nameEmpty')} error={text('nameError')} />
        <TextField label={text('nameDisabled')} disabled defaultValue="Fil d’or" />
        <TextField label={text('nameChecking')} loading defaultValue="Fil d’or" />
        <PhoneField
          label={text('phone')}
          hint={t('styleGuide.fields.phoneHint', { phone: DEMO_PHONE })}
          value={phone}
          onChange={setPhone}
        />
        <OtpInput label={text('code')} value={code} onChange={setCode} />
        <OtpInput
          label={text('codeError')}
          value="048210"
          onChange={nothing}
          error={text('codeErrorText')}
        />
        <OtpInput label={text('codeDisabled')} value="" onChange={nothing} disabled />
        <RatingInput legend={text('note')} value={note} onChange={setNote} />
        <RatingInput
          legend={text('noteError')}
          value={null}
          onChange={nothing}
          error={text('noteErrorText')}
        />
        <RatingInput legend={text('noteDisabled')} value={4} onChange={nothing} disabled />
      </div>
    </Section>
  );
}
