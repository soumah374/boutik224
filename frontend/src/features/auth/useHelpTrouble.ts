import { useEffect } from 'react';
import { ApiError } from '../../api/errors';

const disabled = (error: unknown) => error instanceof ApiError && error.code === 'account_disabled';

/** Dit à `LoginPage` quelle réponse de l'aide répond au message affiché par l'étape. */
export function useHelpTrouble(
  report: (anchor: string | undefined) => void,
  blocked: boolean,
  ...errors: unknown[]
) {
  let anchor: string | undefined;
  if (errors.some(disabled)) anchor = 'compte-desactive';
  else if (blocked) anchor = 'trop-d-essais';
  useEffect(() => {
    report(anchor);
    return () => report(undefined);
  }, [report, anchor]);
}
