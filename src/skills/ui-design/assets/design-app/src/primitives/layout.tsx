import { useEffect, type ReactNode } from "react";
import { Button } from "./controls";
import css from "./primitives.module.css";

export type Space = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;

export interface ScreenProps {
  title: string;
  /** The way back, shown before the title. */
  back?: { label: string; onPress: () => void } | undefined;
  /** Shown after the title: a live status or the screen's actions. */
  aside?: ReactNode;
  children: ReactNode;
}

/** One screen: its title (the page's only h1 and the document title), the way back, the content. */
export function Screen({ title, back, aside, children }: ScreenProps) {
  useEffect(() => {
    document.title = title;
  }, [title]);
  return (
    <main className={css.screen}>
      <header className={css.header}>
        {back ? <Button label={back.label} variant="ghost" onPress={back.onPress} /> : null}
        <h1 className={css.title}>{title}</h1>
        {aside ? <div className={css.aside}>{aside}</div> : null}
      </header>
      <div className={css.body}>{children}</div>
    </main>
  );
}

export interface StackProps {
  gap?: Space;
  direction?: "column" | "row";
  align?: "start" | "center" | "end" | "stretch";
  justify?: "start" | "center" | "end" | "between";
  wrap?: boolean;
  children: ReactNode;
}

const flex = { start: "flex-start", center: "center", end: "flex-end", stretch: "stretch", between: "space-between" };

/** Flex layout, the same model as React Native: a column by default. */
export function Stack(props: StackProps) {
  const { gap = 3, direction = "column", align = "stretch", justify = "start", wrap = false, children } = props;
  return (
    <div
      className={css.stack}
      style={{
        gap: `var(--space-${gap})`,
        flexDirection: direction,
        alignItems: flex[align],
        justifyContent: flex[justify],
        flexWrap: wrap ? "wrap" : "nowrap",
      }}
    >
      {children}
    </div>
  );
}

/** Two columns where the screen is wide enough (main, then side), one column below. */
export function Columns({ main, side }: { main: ReactNode; side: ReactNode }) {
  return (
    <div className={css.columns}>
      <div className={css.columnsInner}>
        <div>{main}</div>
        <div>{side}</div>
      </div>
    </div>
  );
}

export function Card({ children, padding = 4 }: { children: ReactNode; padding?: Space }) {
  return (
    <div className={css.card} style={{ padding: `var(--space-${padding})` }}>
      {children}
    </div>
  );
}
