import type { ReactNode } from "react";
import { Button } from "./controls";
import { Stack } from "./layout";
import css from "./primitives.module.css";
import { Text, type Tone } from "./text";

export interface BadgeProps {
  label: string;
  tone?: Tone;
  /** Read the label out when it changes (a live status), politely. */
  announce?: boolean;
}

/** A short status. Its meaning is in the label, never in the color alone. */
export function Badge({ label, tone = "default", announce = false }: BadgeProps) {
  const badge = (
    <span className={css.badge} data-tone={tone}>
      {label}
    </span>
  );
  return announce ? <span role="status">{badge}</span> : badge;
}

export interface NoticeProps {
  title: string;
  tone?: "info" | "success" | "warning" | "danger";
  children?: ReactNode;
  action?: { label: string; onPress: () => void } | undefined;
}

/** A message about the screen's state. A danger notice is an alert; the others are read politely. */
export function Notice({ title, tone = "info", children, action }: NoticeProps) {
  return (
    <div className={css.notice} data-tone={tone} role={tone === "danger" ? "alert" : "status"}>
      <Stack gap={2} align="start">
        <span className={css.noticeTitle}>{title}</span>
        {children ? <Text>{children}</Text> : null}
        {action ? <Button label={action.label} variant="secondary" onPress={action.onPress} /> : null}
      </Stack>
    </div>
  );
}

/** Placeholder rows while something loads; announced once by its label. */
export function Skeleton({ label, rows = 3 }: { label: string; rows?: number }) {
  return (
    <div className={css.skeleton} role="status" aria-label={label} aria-busy="true">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} className={css.skeletonRow} aria-hidden="true" />
      ))}
    </div>
  );
}
