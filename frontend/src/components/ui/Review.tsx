import { Flag } from 'lucide-react';
import { useId } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from './Button';
import { Rating } from './Rating';
import styles from './Review.module.css';

/** Dates affichées à l'heure de Conakry. */
const day = new Intl.DateTimeFormat('fr-GN', { dateStyle: 'long', timeZone: 'Africa/Conakry' });

interface Props {
  author: string;
  /** Date ISO 8601 (UTC). */
  date: string;
  rating: number;
  text: string;
  onReport?: () => void;
}

export function Review({ author, date, rating, text, onReport }: Props) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <article className={styles.review} aria-labelledby={id}>
      <p id={id} className={styles.author}>
        {author}
      </p>
      <time className={styles.date} dateTime={date}>
        {day.format(new Date(date))}
      </time>
      <Rating value={rating} />
      <p className={styles.text}>{text}</p>
      {onReport && (
        <Button variant="quiet" icon={Flag} onClick={onReport}>
          {t('ui.review.report')}
        </Button>
      )}
    </article>
  );
}
