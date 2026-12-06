import type { ReactNode } from "react";
import css from "./primitives.module.css";

export type Tone = "default" | "muted" | "success" | "warning" | "danger" | "info";

export interface TextProps {
  children: ReactNode;
  variant?: "body" | "small" | "number";
  tone?: "default" | "muted";
  weight?: "regular" | "medium" | "bold";
  /** Cut the text after this many lines. */
  lines?: number | undefined;
  /** Read the text out when it changes, politely: a count or a status that updates live. */
  announce?: boolean;
}

/** All text is inside Text or Heading, as React Native requires. The direction follows the text, so a
 * right-to-left name keeps its order inside a left-to-right line. */
export function Text(props: TextProps) {
  const { children, variant = "body", tone = "default", weight = "regular", lines } = props;
  return (
    <span
      dir="auto"
      role={props.announce ? "status" : undefined}
      className={css.text}
      data-variant={variant}
      data-tone={tone}
      data-weight={weight}
      data-lines={lines}
      style={lines ? { WebkitLineClamp: lines } : undefined}
    >
      {children}
    </span>
  );
}

/** A section title. The screen title (level 1) belongs to Screen. */
export function Heading({ children, level = 2 }: { children: ReactNode; level?: 2 | 3 }) {
  const Tag = level === 2 ? "h2" : "h3";
  return <Tag className={css.heading}>{children}</Tag>;
}
