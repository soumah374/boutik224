import { ArrowRight, MapPin } from 'lucide-react';
import type { MouseEvent, ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { formatGnf } from '../../lib/money';
import { Badge } from './Badge';
import styles from './Card.module.css';
import { Photo, type PhotoSource } from './Photo';
import photo from './Photo.module.css';
import { Skeleton } from './Skeleton';

export interface ListingCardContent {
  /** Absent : la page est déjà celle-là, rien à ouvrir. */
  href?: string | undefined;
  /** La page est déjà celle de `href` : remplace la navigation par ce geste. */
  onOpen?: (() => void) | undefined;
  title: string;
  price: number;
  place: string;
  image?: PhotoSource;
  sponsored?: boolean;
  placeholderIcon?: ReactNode;
  /** Étiquette du métier. */
  tag?: ReactNode;
  /** Mot d'action sous la carte ; le lien reste le titre, qui couvre toute la carte. */
  action?: string;
}

type Props = ({ loading: true } | ({ loading?: false } & ListingCardContent)) & {
  /** Niveau du titre selon la page. */
  headingLevel?: 2 | 3 | 4;
};

export function ListingCard(props: Props) {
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
  const { href, title, price, place, image, sponsored, placeholderIcon, headingLevel = 3 } = props;
  const { tag, action, onOpen } = props;
  // Un clic modifié (nouvel onglet) garde le comportement du navigateur.
  const open = (event: MouseEvent) => {
    if (!onOpen || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onOpen();
  };
  const Heading = `h${headingLevel}` as const;
  return (
    <article className={styles.card}>
      <Photo
        image={image}
        sizes="(min-width: 768px) 320px, 100vw"
        placeholderIcon={placeholderIcon}
      />
      <div className={styles.body}>
        {sponsored && <Badge kind="sponsored" />}
        {tag}
        <Heading className={styles.title}>
          {href === undefined ? (
            title
          ) : (
            <Link className={styles.link} to={href} onClick={open}>
              {title}
            </Link>
          )}
        </Heading>
        <p className={styles.price}>{formatGnf(price)}</p>
        <p className={styles.place}>
          <MapPin size={18} />
          {place}
        </p>
        {action && (
          <span className={styles.action}>
            {action}
            <ArrowRight size={20} />
          </span>
        )}
      </div>
    </article>
  );
}
