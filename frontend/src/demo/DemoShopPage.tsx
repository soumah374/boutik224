/** Vitrine d'exemple de la maquette, sans aucun appel à l'API. Jamais livrée en production. */
import { Clock, MapPin } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { TradeTag } from '../components/ui/TradeTag';
import { BRAND_NAME } from '../config/brand';
import { ContactBar } from '../features/shop-public/ContactBar';
import layout from '../features/shop-public/PublicShop.module.css';
import { ShopLayout } from '../features/shop-public/ShopLayout';
import { demoArtisan, type DemoArtisan } from './artisans';
import ShopDemo from './ShopDemo';

const PICTOGRAM_CODE: Record<string, string | undefined> = {
  couture: 'couture',
  mecanique: 'mecanique',
  electricite: 'electricite-batiment',
  coiffure: 'coiffure',
  restauration: 'restauration-traiteur',
};

function Profile({ artisan }: { artisan: DemoArtisan }) {
  const { t } = useTranslation();

  useEffect(() => {
    document.title = `${artisan.name} – ${BRAND_NAME}`;
    return () => {
      document.title = BRAND_NAME;
    };
  }, [artisan.name]);

  return (
    <main className={layout.page}>
      <ShopLayout trade={PICTOGRAM_CODE[artisan.trade]}>
        <TradeTag trade={artisan.trade} label={artisan.tradeLabel} />
        <h1 className={layout.name}>{artisan.name}</h1>
        <ShopDemo part="profile" artisan={artisan.slug} />
        <p className={layout.description}>{artisan.description}</p>
        <p className={layout.line}>
          <MapPin size={20} />
          <span>{artisan.address}</span>
        </p>
        <p className={layout.line}>
          <Clock size={20} />
          <span>{artisan.hours}</span>
        </p>
        <p className={layout.help}>{t('demoShop.note')}</p>
      </ShopLayout>
      <ShopDemo part="sections" artisan={artisan.slug} />
      {/* Jamais de vrai numéro : les boutons le disent à l'appui. */}
      <ContactBar phone="fictif" whatsapp="fictif" fictitious />
    </main>
  );
}

export default function DemoShopPage({ slug, notFound }: { slug: string; notFound: ReactNode }) {
  const artisan = demoArtisan(slug);
  return artisan ? <Profile key={slug} artisan={artisan} /> : notFound;
}
