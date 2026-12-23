import type { LucideIcon } from 'lucide-react';
import { Button } from './Button';
import styles from './EmptyState.module.css';
import { Motif } from './Motif';

interface Props {
  icon: LucideIcon;
  title: string;
  text: string;
  action?: { label: string; icon: LucideIcon; onClick: () => void };
  headingLevel?: 1 | 2 | 3 | 4;
}

export function EmptyState({ icon: Icon, title, text, action, headingLevel = 2 }: Props) {
  const Heading = `h${headingLevel}` as const;
  return (
    <div className={styles.empty}>
      <Motif />
      <div className={styles.body}>
        <Icon size={40} />
        <Heading className={styles.title}>{title}</Heading>
        <p className={styles.text}>{text}</p>
        {action && (
          <Button icon={action.icon} onClick={action.onClick}>
            {action.label}
          </Button>
        )}
      </div>
    </div>
  );
}
