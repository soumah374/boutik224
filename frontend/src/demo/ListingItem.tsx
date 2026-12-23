/** Une annonce d'exemple, telle que l'accueil et la vitrine la montrent. */
import { ListingCard } from '../components/ui/ListingCard';
import { TradeTag } from '../components/ui/TradeTag';
import { TradePictogram } from '../components/ui/TradePictogram';
import { demoArtisan, demoShopPath } from './artisans';
import type { DemoHomeListing } from './homeListings';

/** Sans `action` (la vitrine de l'artisan), l'annonce ne mène nulle part. */
export function ListingItem({ item, action }: { item: DemoHomeListing; action?: string }) {
  const artisan = demoArtisan(item.artisan)!;
  return (
    <ListingCard
      href={action === undefined ? undefined : demoShopPath(artisan.slug)}
      title={item.title}
      price={item.price}
      place={`${artisan.place} · ${item.kind}`}
      tag={<TradeTag trade={artisan.trade} label={artisan.tradeLabel} />}
      placeholderIcon={<TradePictogram trade={artisan.trade} />}
      {...(action !== undefined && { action })}
    />
  );
}
