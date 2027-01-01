import { ArrowDown, ArrowUp, Pencil, Save, Trash2, X } from 'lucide-react';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { needsReconnect } from '../../api/errors';
import { Button } from '../../components/ui/Button';
import { cx } from '../../components/ui/cx';
import panels from '../../components/ui/Panels.module.css';
import { Photo } from '../../components/ui/Photo';
import { RetryButton } from '../../components/ui/RetryButton';
import { TextField } from '../../components/ui/TextField';
import type { Direction } from '../../lib/useReorder';
import type { Realization } from '../shop-public/useRealizations';
import { captionError, MAX_CAPTION } from './caption';
import styles from '../../components/ui/PhotoList.module.css';
import { galleryMessage, isItemGone, isShopClosed, type Gallery } from './useGallery';

interface CaptionFormProps {
  item: Realization;
  n: number;
  rename: Gallery['rename'];
  onClose: (saved: boolean) => void;
  onLost: (message: string) => void;
}

function CaptionForm({ item, n, rename, onClose, onLost }: CaptionFormProps) {
  const { t } = useTranslation();
  const [caption, setCaption] = useState(item.caption);
  const [problem, setProblem] = useState<{ text: string; failure?: unknown }>();
  const [saving, setSaving] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => field.current?.focus(), []);

  const send = async () => {
    if (saving) return;
    const next = caption.trim();
    const tooLong = captionError(next, t);
    setProblem(tooLong ? { text: tooLong } : undefined);
    if (tooLong) return field.current?.focus();
    if (next === item.caption) return onClose(false);
    setSaving(true);
    try {
      await rename.mutateAsync({ id: item.id, caption: next });
      onClose(true);
    } catch (failure) {
      // Ce formulaire va disparaître avec la réalisation : le message est donné par la page.
      if (isItemGone(failure)) return onLost(t('realizations.errors.gone', { caption: next }));
      if (isShopClosed(failure)) return onLost(galleryMessage(failure, t));
      setProblem({ text: galleryMessage(failure, t), failure });
      setSaving(false);
    }
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send();
  };

  return (
    <form className={cx(panels.column, styles.form)} noValidate onSubmit={submit}>
      <TextField
        ref={field}
        label={t('realizations.caption.labelOf', { n })}
        hint={t('realizations.caption.hint', { max: MAX_CAPTION })}
        error={problem?.text}
        announce="alert"
        value={caption}
        onChange={(event) => setCaption(event.target.value)}
      />
      {needsReconnect(problem?.failure) && (
        <RetryButton error={problem?.failure} onRetry={() => void send()} />
      )}
      <div className={panels.actions}>
        <Button type="submit" icon={Save} loading={saving}>
          {t('realizations.caption.save')}
        </Button>
        <Button variant="secondary" icon={X} disabled={saving} onClick={() => onClose(false)}>
          {t('common.cancel')}
        </Button>
      </div>
    </form>
  );
}

interface Props {
  item: Realization;
  index: number;
  count: number;
  /** Vitrine fermée : seul le retrait reste permis. */
  closed: boolean;
  /** Un nouvel ordre s'enregistre : rien ne bouge avant la réponse. */
  frozen: boolean;
  rename: Gallery['rename'];
  onRenamed: () => void;
  onLost: (message: string) => void;
  onMove: (id: number, direction: Direction) => void;
  onRemove: (id: number) => void;
}

export function RealizationItem({
  item,
  index,
  count,
  closed,
  frozen,
  rename,
  onRenamed,
  onLost,
  onMove,
  onRemove,
}: Props) {
  const { t } = useTranslation();
  const n = index + 1;
  const [editing, setEditing] = useState(false);
  const edit = useRef<HTMLButtonElement>(null);
  const wasEditing = useRef(false);
  useEffect(() => {
    if (wasEditing.current && !editing) edit.current?.focus();
    wasEditing.current = editing;
  }, [editing]);

  const move = (direction: Direction, Icon: typeof ArrowUp, disabled: boolean) => (
    <Button
      variant="secondary"
      icon={Icon}
      disabled={disabled || frozen}
      data-move={`${item.id}-${direction}`}
      aria-label={t(`realizations.${direction}Of`, { n })}
      onClick={() => onMove(item.id, direction)}
    >
      {t(`realizations.${direction}`)}
    </Button>
  );

  return (
    <li className={cx(panels.card, styles.item)}>
      <div className={styles.photo}>
        <Photo
          image={{
            src: item.src,
            srcSet: item.srcSet,
            alt: t('publicShop.realization', { n }),
          }}
          sizes="120px"
        />
      </div>
      <div className={styles.body}>
        {editing && !closed ? (
          <CaptionForm
            item={item}
            n={n}
            rename={rename}
            onLost={onLost}
            onClose={(saved) => {
              setEditing(false);
              if (saved) onRenamed();
            }}
          />
        ) : (
          <>
            <p className={item.caption ? undefined : panels.muted}>
              {item.caption || t('realizations.caption.none')}
            </p>
            <div className={panels.actions}>
              {!closed && (
                <>
                  {move('up', ArrowUp, index === 0)}
                  {move('down', ArrowDown, index === count - 1)}
                  <Button
                    ref={edit}
                    variant="secondary"
                    icon={Pencil}
                    aria-label={t('realizations.caption.editOf', { n })}
                    onClick={() => setEditing(true)}
                  >
                    {t('realizations.caption.edit')}
                  </Button>
                </>
              )}
              <Button
                variant="danger"
                icon={Trash2}
                aria-label={t('realizations.removeOf', { n })}
                onClick={() => onRemove(item.id)}
              >
                {t('realizations.remove')}
              </Button>
            </div>
          </>
        )}
      </div>
    </li>
  );
}
