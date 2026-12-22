import { MapPin } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, type BadgeKind } from './Badge';
import styles from './Card.module.css';
import { Photo, type PhotoSource } from './Photo';
import photo from './Photo.module.css';
import { Rating } from './Rating';
import { Skeleton } from './Skeleton';
import type { TradeKind } from './TradePictogram';
import { TradeTag } from './TradeTag';

export interface ArtisanCardContent {
  href: string;
  name: string;
  trades: { trade: TradeKind; label: string }[];
  place: string;
  rating: number | null;
  reviewCount?: number;
  badges?: BadgeKind[];
  image?: PhotoSource;
}

type Props = ({ loading: true } | ({ loading?: false } & ArtisanCardContent)) & {
  headingLevel?: 2 | 3 | 4;
};

export function ArtisanCard(props: Props) {
  if (props.loading) {
    return (
      <div className={styles.card}>
        <div className={photo.loading} aria-hidden="true" />
        <div className={styles.body}>
          <Skeleton lines={3} />
        </div>
      </div>
    );
  }
  const { href, name, trades, place, rating, reviewCount, badges, image } = props;
  const Heading = `h${props.headingLevel ?? 3}` as const;
  return (
    <article className={styles.card}>
      <Photo image={image} sizes="(min-width: 768px) 320px, 100vw" />
      <div className={styles.body}>
        <Heading className={styles.title}>
          <Link className={styles.link} to={href}>
            {name}
          </Link>
        </Heading>
        <Rating value={rating} count={reviewCount} />
        <p className={styles.place}>
          <MapPin size={18} />
          {place}
        </p>
        <div className={styles.row}>
          {trades.map(({ trade, label }) => (
            <TradeTag key={trade} trade={trade} label={label} />
          ))}
        </div>
        {badges && badges.length > 0 && (
          <div className={styles.row}>
            {badges.map((kind) => (
              <Badge key={kind} kind={kind} />
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
