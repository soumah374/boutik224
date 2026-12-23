import { Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '../../components/ui/Button';
import { OtpInput } from '../../components/ui/OtpInput';
import { PhoneField } from '../../components/ui/PhoneField';
import { RatingInput } from '../../components/ui/RatingInput';
import { TextField } from '../../components/ui/TextField';
import { DEMO_PHONE } from '../../demo/data';
import { Section } from './Section';
import styles from './StylePage.module.css';

export function ButtonSamples() {
  const { t } = useTranslation();
  const action = (key: string) => t(`styleGuide.actions.${key}`);
  return (
    <Section name="buttons">
      <div className={styles.row}>
        <Button icon={Plus}>{action('publish')}</Button>
        <Button variant="secondary">{action('listings')}</Button>
        <Button variant="quiet">{action('later')}</Button>
        <Button variant="danger" icon={Trash2}>
          {action('delete')}
        </Button>
        <Button variant="secondary" disabled>
          {t('styleGuide.states.disabled')}
        </Button>
        <Button variant="secondary" loading loadingLabel={t('styleGuide.states.loading')}>
          {t('styleGuide.states.loading')}
        </Button>
      </div>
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
        <TextField label={text('fullName')} placeholder={text('fullNameExample')} />
        <PhoneField
          label={text('phoneWrong')}
          value="612"
          onChange={nothing}
          error={text('phoneError')}
        />
        <OtpInput
          label={text('codeError')}
          value="12"
          onChange={nothing}
          error={text('codeErrorText')}
        />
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
        <OtpInput label={text('code')} hint={text('codeHint')} value={code} onChange={setCode} />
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
