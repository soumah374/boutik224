/** Une annonce d'exemple, telle que l'accueil et la vitrine la montrent. */
import { ListingCard } from '../components/ui/ListingCard';
import { TradeTag } from '../components/ui/TradeTag';
import { TradePictogram } from '../components/ui/TradePictogram';
import { demoArtisan, demoShopPath } from './artisans';
import type { DemoHomeListing } from './homeListings';

export function ListingItem({ item, action }: { item: DemoHomeListing; action: string }) {
  const artisan = demoArtisan(item.artisan)!;
  return (
    <ListingCard
      href={demoShopPath(artisan.slug)}
      title={item.title}
      price={item.price}
      place={`${artisan.place} · ${item.kind}`}
      tag={<TradeTag trade={artisan.trade} label={artisan.tradeLabel} />}
      placeholderIcon={<TradePictogram trade={artisan.trade} />}
      action={action}
    />
  );
}
