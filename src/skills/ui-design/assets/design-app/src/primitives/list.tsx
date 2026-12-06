import type { ReactNode } from "react";
import css from "./primitives.module.css";

/** A list with a name; on a phone it becomes a FlatList. */
export function List({ label, children }: { label: string; children: ReactNode }) {
  return (
    <ul className={css.list} aria-label={label}>
      {children}
    </ul>
  );
}

export interface ListRowProps {
  title: string;
  subtitle?: string | undefined;
  meta?: string | undefined;
  trailing?: ReactNode;
  /** Mark the row as just changed; say why in a badge too, color is not enough. */
  highlight?: boolean;
  /** A row that opens something is one button; without onPress it is plain content. */
  onPress?: (() => void) | undefined;
}

export function ListRow({ title, subtitle, meta, trailing, highlight = false, onPress }: ListRowProps) {
  const content = (
    <>
      <span className={css.rowMain}>
        <span className={css.rowTitle} dir="auto">
          {title}
        </span>
        {subtitle ? (
          <span className={css.rowSubtitle} dir="auto">
            {subtitle}
          </span>
        ) : null}
      </span>
      {meta ? (
        <span className={css.rowMeta} dir="auto">
          {meta}
        </span>
      ) : null}
      {trailing ? <span className={css.rowTrailing}>{trailing}</span> : null}
    </>
  );
  return (
    <li className={css.item}>
      {onPress ? (
        <button type="button" className={css.row} data-highlight={highlight || undefined} onClick={onPress}>
          {content}
        </button>
      ) : (
        <div className={css.row} data-highlight={highlight || undefined}>
          {content}
        </div>
      )}
    </li>
  );
}
