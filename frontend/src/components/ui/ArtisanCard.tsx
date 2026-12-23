import { MapPin } from 'lucide-react';
import { Link } from 'react-router-dom';
import { Badge, type BadgeKind } from './Badge';
import styles from './Card.module.css';
import type { PhotoSource } from './Photo';
import { Rating } from './Rating';
import { Skeleton } from './Skeleton';
import { TradePictogram, type TradeKind } from './TradePictogram';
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

/** En ligne : la vignette à gauche, le métier, le nom, le lieu et la note à droite. */
export function ArtisanCard(props: Props) {
  if (props.loading) {
    return (
      <div className={styles.row}>
        <div className={styles.thumb} aria-hidden="true" />
        <div className={styles.body}>
          <Skeleton lines={3} />
        </div>
      </div>
    );
  }
  const { href, name, trades, place, rating, reviewCount, badges, image } = props;
  const Heading = `h${props.headingLevel ?? 3}` as const;
  return (
    <article className={styles.row}>
      <div className={styles.thumb} data-thumb>
        {image ? (
          <img src={image.src} srcSet={image.srcSet} sizes="112px" alt={image.alt} loading="lazy" />
        ) : (
          trades[0] && (
            <span className={styles.disc}>
              <TradePictogram trade={trades[0].trade} size={28} />
            </span>
          )
        )}
      </div>
      <div className={styles.body}>
        <div className={styles.tags}>
          {trades.map(({ trade, label }) => (
            <TradeTag key={trade} trade={trade} label={label} />
          ))}
        </div>
        <Heading className={styles.title}>
          <Link className={styles.link} to={href}>
            {name}
          </Link>
        </Heading>
        <p className={styles.place}>
          <MapPin size={18} />
          {place}
        </p>
        <Rating value={rating} count={reviewCount} stars={false} />
        {badges && badges.length > 0 && (
          <div className={styles.tags}>
            {badges.map((kind) => (
              <Badge key={kind} kind={kind} />
            ))}
          </div>
        )}
      </div>
    </article>
  );
}
