import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { RequireAuth } from '../features/auth/RequireAuth';

const LoginPage = lazy(() => import('../features/auth/LoginPage'));
const ProfilePage = lazy(() => import('../features/profile/ProfilePage'));
const ShopPhotosPage = lazy(() => import('../features/shop-photos/ShopPhotosPage'));
const ShopPage = lazy(() => import('../features/shop/ShopPage'));
const ShopCreatePage = lazy(() => import('../features/shop/ShopCreatePage'));
const ShopEditPage = lazy(() => import('../features/shop/ShopEditPage'));
// Guide de style : développement et version de démonstration (`vite build --mode demo`) seulement.
// La condition est écrite ici pour que la version de production n'embarque pas la page.
const StylePage =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? lazy(() => import('../features/style-guide/StylePage'))
    : null;

function PageSkeleton() {
  return <div role="status" aria-label="Chargement" className="skeleton" />;
}

export function AppRoutes() {
  const { pathname } = useLocation();
  return (
    <ErrorBoundary resetKey={pathname}>
      <Suspense fallback={<PageSkeleton />}>
        <Routes>
          <Route path="/connexion" element={<LoginPage />} />
          {StylePage && <Route path="/style" element={<StylePage />} />}
          <Route element={<RequireAuth />}>
            <Route path="/profil" element={<ProfilePage />} />
            <Route path="/vitrine/photos" element={<ShopPhotosPage />} />
            <Route path="/vitrine" element={<ShopPage />} />
            <Route path="/vitrine/nouvelle" element={<ShopCreatePage />} />
            <Route path="/vitrine/modifier" element={<ShopEditPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/profil" replace />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
