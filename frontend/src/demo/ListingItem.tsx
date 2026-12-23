/** Une annonce d'exemple, telle que l'accueil et la vitrine la montrent. */
import { ListingCard } from '../components/ui/ListingCard';
import { TradeTag } from '../components/ui/TradeTag';
import { TradePictogram } from '../components/ui/TradePictogram';
import { demoArtisan, demoShopPath } from './artisans';
import type { DemoHomeListing } from './homeListings';

interface Props {
  item: DemoHomeListing;
  action: string;
  /** Sur la vitrine de l'artisan, déjà ouverte : remplace la navigation. */
  onOpen?: () => void;
}

export function ListingItem({ item, action, onOpen }: Props) {
  const artisan = demoArtisan(item.artisan)!;
  return (
    <ListingCard
      href={demoShopPath(artisan.slug)}
      onOpen={onOpen}
      title={item.title}
      price={item.price}
      place={`${artisan.place} · ${item.kind}`}
      tag={<TradeTag trade={artisan.trade} label={artisan.tradeLabel} />}
      placeholderIcon={<TradePictogram trade={artisan.trade} />}
      action={action}
    />
  );
}
