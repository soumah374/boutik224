/** Ce que l'API ne fournit pas encore sur la vitrine. Jamais livré en production. */
import { useId, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from '../components/ui/Badge';
import { Photo } from '../components/ui/Photo';
import { Rating } from '../components/ui/Rating';
import { Review } from '../components/ui/Review';
import { TradePictogram } from '../components/ui/TradePictogram';
import i18n from '../i18n';
import { demoArtisan } from './artisans';
import { demoHomeListings } from './homeListings';
import { ListingItem } from './ListingItem';
import texts from './shop.json';
import styles from './ShopDemo.module.css';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

/** Avis d'exemple : ceux de la maquette. */
const REVIEWS = [
  { key: 'demoShop.reviewOne', date: '2026-12-12T10:00:00Z', rating: 5 },
  { key: 'demoShop.reviewTwo', date: '2026-11-28T10:00:00Z', rating: 4 },
];

interface Props {
  part: 'profile' | 'sections';
  /** Artisan fictif ; absent sur une vitrine de l'API, qui n'a ni annonces d'exemple. */
  artisan?: string;
}

/** « Voir la vitrine » sur la vitrine elle-même : retour en haut, focus compris. */
function backToProfile() {
  document.getElementById('contenu')?.focus({ preventScroll: true });
  document.documentElement.scrollTop = 0;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId();
  return (
    <section className={styles.section} aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      {children}
    </section>
  );
}

export default function ShopDemo({ part, artisan: slug }: Props) {
  const { t } = useTranslation();
  const artisan = slug === undefined ? undefined : demoArtisan(slug);

  if (part === 'profile') {
    return (
      <>
        <Rating value={artisan?.rating ?? 4.5} count={artisan?.reviews ?? 12} />
        <div className={styles.badges}>
          {(artisan?.badges ?? ['phone', 'field']).map((kind) => (
            <Badge key={kind} kind={kind} />
          ))}
        </div>
      </>
    );
  }

  const trade = artisan?.trade ?? 'couture';
  const listings = demoHomeListings.filter((item) => item.artisan === slug);
  // Seule la première vitrine d'exemple, et celles de l'API, ont des avis.
  const reviews = slug === undefined || slug === 'aissatou' ? REVIEWS : [];
  return (
    <>
      <Section title={t('demoShop.work')}>
        <p className={styles.lead}>{t('demoShop.workLead')}</p>
        <ul className={styles.work}>
          {[1, 2, 3].map((n) => (
            <li key={n}>
              <Photo sizes="33vw" placeholderIcon={<TradePictogram trade={trade} />} />
              <p>{t('demoShop.caption', { n })}</p>
            </li>
          ))}
        </ul>
      </Section>
      {artisan && (
        <Section title={t('demoShop.listings')}>
          <ul className={styles.listings}>
            {listings.map((item) => (
              <li key={item.id}>
                <ListingItem item={item} action={t('demoShop.seeShop')} onOpen={backToProfile} />
              </li>
            ))}
          </ul>
        </Section>
      )}
      <Section title={t('demoShop.reviews')}>
        {reviews.length === 0 ? (
          <p className={styles.lead}>{t('demoShop.noReviews')}</p>
        ) : (
          <div className={styles.reviews}>
            {reviews.map(({ key, date, rating }) => (
              <Review
                key={key}
                author={t('demoShop.author')}
                date={date}
                rating={rating}
                text={t(key)}
              />
            ))}
          </div>
        )}
      </Section>
    </>
  );
}
