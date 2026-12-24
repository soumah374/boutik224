import { Plus, RotateCcw } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ArtisanCard } from '../../components/ui/ArtisanCard';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { ListingCard } from '../../components/ui/ListingCard';
import { LoyaltyCard } from '../../components/ui/LoyaltyCard';
import { QrCode } from '../../components/ui/QrCode';
import { Rating } from '../../components/ui/Rating';
import { Review } from '../../components/ui/Review';
import { TradeTag } from '../../components/ui/TradeTag';
import {
  demoArtisan,
  demoLoyalty,
  demoQrValue,
  demoReview,
  demoSponsored,
  demoTrades,
} from '../../demo/data';
import { demoArtisans, demoShopPath } from '../../demo/artisans';
import { demoHomeListings } from '../../demo/homeListings';
import { ListingItem } from '../../demo/ListingItem';
import { Section } from './Section';
import styles from './StylePage.module.css';

const nothing = () => undefined;
const artisan = demoArtisans[0]!;
const SEE_SHOP = 'Voir la vitrine';

export function CardSamples() {
  return (
    <Section name="cards">
      <div className={styles.grid}>
        <ListingItem item={demoHomeListings[0]!} action={SEE_SHOP} />
        <ArtisanCard
          href={demoShopPath(artisan.slug)}
          name={artisan.name}
          trades={[{ trade: artisan.trade, label: artisan.tradeLabel }]}
          place={`${artisan.place} · ${artisan.distance}`}
          rating={artisan.rating}
          reviewCount={artisan.reviews}
        />
        <Review {...demoReview} onReport={nothing} />
        <ListingCard {...demoSponsored} />
        <ListingCard loading />
        <ArtisanCard {...demoArtisan} />
        <ArtisanCard loading />
      </div>
    </Section>
  );
}

export function TagSamples() {
  const { t } = useTranslation();
  const [chosen, setChosen] = useState<string[]>(['couture']);
  return (
    <Section name="tags">
      <div className={styles.row}>
        {demoTrades.map(({ trade, label }) => (
          <TradeTag
            key={trade}
            trade={trade}
            label={label}
            selected={chosen.includes(trade)}
            onToggle={() =>
              setChosen((list) =>
                list.includes(trade) ? list.filter((code) => code !== trade) : [...list, trade],
              )
            }
          />
        ))}
        <TradeTag
          trade="telephonie"
          label={t('styleGuide.states.disabledTrade')}
          onToggle={nothing}
          disabled
        />
      </div>
      <div className={styles.row}>
        {demoTrades.slice(0, 3).map((trade) => (
          <TradeTag key={trade.trade} {...trade} />
        ))}
      </div>
      <div className={styles.row}>
        <Badge kind="phone" />
        <Badge kind="pro" />
        <Badge kind="field" />
        <Badge kind="sponsored" />
      </div>
      <div className={styles.row}>
        <Rating value={4.5} count={12} />
        <Rating value={null} />
      </div>
    </Section>
  );
}

export function LoyaltySamples() {
  const { t } = useTranslation();
  const [stamps, setStamps] = useState(demoLoyalty.stamps);
  const full = stamps >= demoLoyalty.total;
  return (
    <Section name="loyalty">
      <div className={styles.grid}>
        <div className={styles.stack}>
          <LoyaltyCard
            {...demoLoyalty}
            headingLevel={4}
            stamps={stamps}
            justStamped={stamps > demoLoyalty.stamps}
          />
          <Button
            variant="secondary"
            icon={full ? RotateCcw : Plus}
            onClick={() => setStamps(full ? demoLoyalty.stamps : stamps + 1)}
          >
            {full ? t('styleGuide.actions.restart') : t('styleGuide.actions.stamp')}
          </Button>
        </div>
        <LoyaltyCard {...demoLoyalty} headingLevel={4} stamps={demoLoyalty.total} framed={false} />
        <LoyaltyCard loading />
        <LoyaltyCard error={t('styleGuide.loyaltyError')} onRetry={nothing} />
        <QrCode value={demoQrValue} label={t('styleGuide.qrLabel')} />
        {/* Trop longue pour un QR code : montre l'état d'erreur. */}
        <QrCode value={'x'.repeat(4000)} label={t('styleGuide.qrLabel')} />
      </div>
    </Section>
  );
}
