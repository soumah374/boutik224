/** Recherche, artisans et annonces d'exemple de l'accueil. Jamais livrés en production. */
import { ChevronDown, Phone, RotateCcw, Search, SearchX, Store } from 'lucide-react';
import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { ArtisanCard } from '../components/ui/ArtisanCard';
import { Button } from '../components/ui/Button';
import { EmptyState } from '../components/ui/EmptyState';
import { useHomeFilters } from '../features/home/useHomeFilters';
import { useCommunes } from '../features/shop/referentialsApi';
import i18n from '../i18n';
import { demoArtisan, demoArtisans, demoShopPath, type DemoArtisan } from './artisans';
import texts from './home.json';
import styles from './HomeDemo.module.css';
import { demoHomeListings } from './homeListings';
import { ListingItem } from './ListingItem';
import { useReturnToPlace } from './useReturnToPlace';

i18n.addResourceBundle('fr', 'translation', texts, true, true);

const PAGE = 6;

/** Comparaison sans majuscules ni accents. */
const plain = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '')
    .toLowerCase();

/** Les choix de l'accueil, appliqués à un artisan et au texte qui le présente. */
function useMatches() {
  const { q, metier, ...chosen } = useHomeFilters();
  // Comme la liste : une commune ou un quartier inconnus valent « Tout Conakry ».
  const communes = useCommunes().data;
  const commune = communes?.find((c) => c.code === chosen.commune);
  const quartier = commune?.quartiers.find((item) => item.code === chosen.quartier);
  return (artisan: DemoArtisan, title = '') =>
    (!q ||
      plain(`${title} ${artisan.name} ${artisan.tradeLabel} ${artisan.place}`).includes(
        plain(q),
      )) &&
    (!metier || artisan.trades.includes(metier)) &&
    (!commune || artisan.commune === commune.code) &&
    (!quartier || artisan.quartier === quartier.code);
}

export function DemoSearch() {
  const { t } = useTranslation();
  const { q, update } = useHomeFilters();
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);

  return (
    <form
      role="search"
      className={styles.search}
      onSubmit={(event) => {
        event.preventDefault();
        update({ q: text.trim() });
      }}
    >
      <label htmlFor="home-search">{t('demoHome.searchLabel')}</label>
      <div className={styles.row}>
        <input
          id="home-search"
          type="search"
          value={text}
          placeholder={t('demoHome.searchHint')}
          onChange={(e) => setText(e.target.value)}
        />
        <Button type="submit" icon={Search} className={styles.submit}>
          {t('demoHome.search')}
        </Button>
      </div>
    </form>
  );
}

/** Les trois gestes, en image : un rappel, rien à toucher. */
export function DemoPanel() {
  const { t } = useTranslation();
  const steps = [
    ['demoHome.stepSearch', Search],
    ['demoHome.stepShop', Store],
    ['demoHome.stepCall', Phone],
  ] as const;
  return (
    <aside className={styles.panel}>
      <h2>{t('demoHome.panel')}</h2>
      <ul>
        {steps.map(([key, Icon]) => (
          <li key={key}>
            <span className={styles.step} aria-hidden="true">
              <Icon size={20} />
            </span>
            {t(key)}
          </li>
        ))}
      </ul>
    </aside>
  );
}

/** `action` : le bouton « Près de chez moi », à droite du titre. */
export function DemoArtisans({ action }: { action: ReactNode }) {
  const { t } = useTranslation();
  const matches = useMatches();
  const id = useId();
  const shown = demoArtisans.filter((artisan) => matches(artisan));

  return (
    <section aria-labelledby={id} className={styles.section}>
      <div className={styles.head}>
        <div>
          <h2 id={id}>{t('demoHome.artisans')}</h2>
          <p>{t('demoHome.artisansLead')}</p>
        </div>
        {action}
      </div>
      {shown.length === 0 ? (
        <p>{t('demoHome.noArtisan')}</p>
      ) : (
        <ul className={styles.artisans}>
          {shown.map((artisan) => (
            <li key={artisan.slug}>
              <ArtisanCard
                href={demoShopPath(artisan.slug)}
                name={artisan.name}
                trades={[{ trade: artisan.trade, label: artisan.tradeLabel }]}
                place={`${artisan.place} · ${artisan.distance}`}
                rating={artisan.rating}
                reviewCount={artisan.reviews}
              />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function DemoListings() {
  const { t } = useTranslation();
  const { update } = useHomeFilters();
  const matches = useMatches();
  const id = useId();
  const [pages, setPages] = useReturnToPlace();
  const matching = demoHomeListings.filter((item) =>
    matches(demoArtisan(item.artisan)!, item.title),
  );
  const shown = matching.slice(0, pages * PAGE);
  const list = useRef<HTMLUListElement>(null);
  const toFocus = useRef<number>();
  // Le bouton disparaît avec la dernière page : le focus va à la première annonce ajoutée.
  useEffect(() => {
    if (toFocus.current === undefined) return;
    list.current?.querySelectorAll<HTMLElement>('article a')[toFocus.current]?.focus();
    toFocus.current = undefined;
  }, [pages]);

  return (
    <section aria-labelledby={id} className={styles.section}>
      <div className={styles.head}>
        <div>
          <h2 id={id}>{t('demoHome.listings')}</h2>
          <p>{t('demoHome.listingsLead')}</p>
        </div>
        <p role="status" className={styles.count}>
          {t('demoHome.count', { count: shown.length })}
        </p>
      </div>
      {matching.length === 0 ? (
        <EmptyState
          icon={SearchX}
          headingLevel={3}
          title={t('demoHome.emptyTitle')}
          text={t('demoHome.emptyText')}
          action={{
            label: t('demoHome.showAll'),
            icon: RotateCcw,
            onClick: () => {
              setPages(1);
              update({ q: '', metier: '', commune: '', quartier: '' });
            },
          }}
        />
      ) : (
        <ul ref={list} className={styles.listings}>
          {shown.map((item) => (
            <li key={item.id}>
              <ListingItem item={item} action={t('demoHome.seeShop')} />
            </li>
          ))}
        </ul>
      )}
      {matching.length > shown.length && (
        <Button
          variant="secondary"
          icon={ChevronDown}
          className={styles.more}
          onClick={() => {
            toFocus.current = shown.length;
            setPages(pages + 1);
          }}
        >
          {t('ui.loadMore')}
        </Button>
      )}
    </section>
  );
}
