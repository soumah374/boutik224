import { lazy, Suspense, useContext, useDeferredValue } from 'react';
import { Navigate, Route, Routes, UNSAFE_LocationContext } from 'react-router-dom';
import { AppShell, PageSkeleton } from '../components/layout/AppShell';
import { ComingSoon } from '../components/layout/ComingSoon';
import { PageLoading } from '../components/layout/PageLoading';
import { RequireAuth } from '../features/auth/RequireAuth';

const HomeRoute = lazy(() => import('../features/welcome/HomeRoute'));
const Welcome = lazy(() => import('../features/welcome/Welcome'));
const LoginPage = lazy(() => import('../features/auth/LoginPage'));
const HelpPage = lazy(() => import('../features/help/HelpPage'));
const ConsentPage = lazy(() => import('../features/legal/ConsentPage'));
const LegalPage = lazy(() => import('../features/legal/LegalPage'));
const ProfilePage = lazy(() => import('../features/profile/ProfilePage'));
const ShopPhotosPage = lazy(() => import('../features/shop-photos/ShopPhotosPage'));
const ShopRealizationsPage = lazy(
  () => import('../features/shop-realizations/ShopRealizationsPage'),
);
const ShopQrPage = lazy(() => import('../features/shop-qr/ShopQrPage'));
const ShopPage = lazy(() => import('../features/shop/ShopPage'));
const ShopCreatePage = lazy(() => import('../features/shop/ShopCreatePage'));
const ShopEditPage = lazy(() => import('../features/shop/ShopEditPage'));
const VitrinesPage = lazy(() => import('../features/shop/VitrinesPage'));
// Administration : ni dans le bundle initial, ni dans la copie hors ligne (vite.config.ts).
const AdminLayout = lazy(() => import('../features/admin/AdminLayout'));
const AdminDashboardPage = lazy(() => import('../features/admin/AdminDashboardPage'));
const CardsPage = lazy(() => import('../features/loyalty/CardsPage'));
const PublicShopPage = lazy(() => import('../features/shop-public/PublicShopPage'));
// Guide de style : développement et version de démonstration (`vite build --mode demo`) seulement.
// La condition est écrite ici pour que la version de production n'embarque pas la page.
const StylePage =
  import.meta.env.DEV || import.meta.env.MODE === 'demo'
    ? lazy(() => import('../features/style-guide/StylePage'))
    : null;

// Constant : `<Navigate>` renaviguerait à chaque rendu avec un objet neuf.
const REDIRECTED = { redirected: true };

export function AppRoutes() {
  // L'adresse change dès l'appui ; l'écran suit quand le code de la page est là. D'ici là, la
  // précédente reste affichée, et les deux valeurs diffèrent.
  // Tout le contexte est différé : `<Routes location>` remplacerait le type de navigation par « POP »,
  // que « Mes cartes » et l'accueil lisent pour rendre sa place à la personne.
  const current = useContext(UNSAFE_LocationContext);
  const shown = useDeferredValue(current);
  return (
    <Suspense fallback={<PageSkeleton />}>
      <PageLoading pending={shown !== current} />
      <UNSAFE_LocationContext.Provider value={shown}>
        <Routes>
          <Route element={<AppShell />}>
            {StylePage && <Route path="/style" element={<StylePage />} />}
            <Route path="/" element={<HomeRoute />} />
            <Route path="/bienvenue" element={<Welcome />} />
            <Route path="/aide" element={<HelpPage />} />
            <Route path="/conditions" element={<LegalPage key="terms" document="terms" />} />
            <Route
              path="/confidentialite"
              element={<LegalPage key="privacy" document="privacy" />}
            />
            <Route path="/recherche" element={<ComingSoon page="search" />} />
            <Route path="/cartes" element={<CardsPage />} />
            <Route path="/cartes/:cardId" element={<CardsPage />} />
            {/* Cible des liens courts et des QR codes : publique, sans compte. */}
            <Route path="/shops/:shopId" element={<PublicShopPage />} />
            <Route path="/annonces/:listingId" element={<ComingSoon page="listing" />} />
            <Route path="/vitrines" element={<VitrinesPage />} />
            <Route path="/connexion" element={<LoginPage />} />
            <Route element={<RequireAuth />}>
              <Route path="/accord" element={<ConsentPage />} />
              <Route path="/profil" element={<ProfilePage />} />
              <Route path="/vitrine/photos" element={<ShopPhotosPage />} />
              <Route path="/vitrine/realisations" element={<ShopRealizationsPage />} />
              <Route path="/vitrine/qr" element={<ShopQrPage />} />
              <Route path="/vitrine" element={<ShopPage />} />
              <Route path="/vitrine/nouvelle" element={<ShopCreatePage />} />
              <Route path="/vitrine/modifier" element={<ShopEditPage />} />
              <Route path="/administration" element={<AdminLayout />}>
                <Route index element={<AdminDashboardPage />} />
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace state={REDIRECTED} />} />
          </Route>
        </Routes>
      </UNSAFE_LocationContext.Provider>
    </Suspense>
  );
}
