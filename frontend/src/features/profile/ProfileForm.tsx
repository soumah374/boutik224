import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { z } from 'zod';
import { fieldErrors, messageFor } from '../../api/errors';
import { useUpdateProfile, type Profile } from './profileApi';

type FormValues = { full_name: string; language: 'fr' };
const FIELDS = ['full_name', 'language'] as const;

export function ProfileForm({ profile }: { profile: Profile }) {
  const { t } = useTranslation();
  const update = useUpdateProfile();
  const schema = z.object({
    full_name: z.string().max(100, t('profile.edit.nameTooLong')),
    language: z.literal('fr'),
  });
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: profile.full_name, language: 'fr' },
  });
  const { errors } = form.formState;

  const submit = form.handleSubmit((values) => {
    update.mutate(
      { full_name: values.full_name, language: values.language },
      {
        onSuccess: (saved) => form.reset({ full_name: saved.full_name, language: 'fr' }),
        onError: (error) => {
          const byField = fieldErrors(error);
          for (const field of FIELDS) {
            const message = byField[field];
            if (message) form.setError(field, { type: 'server', message });
          }
        },
      },
    );
  });

  const hasFieldError = Boolean(errors.full_name || errors.language);
  const generalError = update.error && !hasFieldError ? messageFor(update.error) : undefined;

  return (
    <form noValidate onSubmit={(e) => void submit(e)} aria-labelledby="profile-edit-title">
      <h2 id="profile-edit-title">{t('profile.edit.title')}</h2>
      <label htmlFor="full_name">{t('profile.edit.name')}</label>
      <input
        id="full_name"
        autoComplete="name"
        aria-invalid={errors.full_name ? true : undefined}
        aria-describedby={errors.full_name ? 'full_name-error' : undefined}
        {...form.register('full_name', { onChange: () => update.reset() })}
      />
      {errors.full_name && <p id="full_name-error">{errors.full_name.message}</p>}

      <label htmlFor="language">{t('profile.edit.language')}</label>
      <select
        id="language"
        aria-invalid={errors.language ? true : undefined}
        aria-describedby={errors.language ? 'language-error' : undefined}
        {...form.register('language', { onChange: () => update.reset() })}
      >
        <option value="fr">{t('profile.edit.languages.fr')}</option>
      </select>
      {errors.language && <p id="language-error">{errors.language.message}</p>}

      {generalError && <p role="alert">{generalError}</p>}
      {update.isSuccess && (
        <p role="status" aria-label={t('profile.edit.saved')}>
          {t('profile.edit.saved')}
        </p>
      )}
      <button type="submit" disabled={update.isPending}>
        {update.isPending ? t('profile.edit.saving') : t('profile.edit.save')}
      </button>
    </form>
  );
}
