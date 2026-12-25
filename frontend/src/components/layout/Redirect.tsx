import { Navigate, type NavigateProps } from 'react-router-dom';
import { PageSkeleton } from './AppShell';

/** `<Navigate>` ne dessine rien : le squelette tient la place tant que la page visée n'est pas là. */
export function Redirect(props: NavigateProps) {
  return (
    <>
      <Navigate {...props} />
      <PageSkeleton />
    </>
  );
}
