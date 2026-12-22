import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth } from '../features/auth/RequireAuth';

const LoginPage = lazy(() => import('../features/auth/LoginPage'));
const ProfilePage = lazy(() => import('../features/profile/ProfilePage'));
const ShopPhotosPage = lazy(() => import('../features/shop-photos/ShopPhotosPage'));

function PageSkeleton() {
  return <div role="status" aria-label="Chargement" className="skeleton" />;
}

export function AppRoutes() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Routes>
        <Route path="/connexion" element={<LoginPage />} />
        <Route element={<RequireAuth />}>
          <Route path="/profil" element={<ProfilePage />} />
          <Route path="/vitrine/photos" element={<ShopPhotosPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/profil" replace />} />
      </Routes>
    </Suspense>
  );
}
