// Design tokens in one place. Sizes are points (iOS) / dp (Android).
export const colors = {
  text: "#111111",
  muted: "#555555",
  border: "#8a8a8a",
  primary: "#1d4ed8",
  onPrimary: "#ffffff",
  danger: "#b91c1c",
  dangerBackground: "#fee2e2",
  info: "#1e3a8a",
  infoBackground: "#dbeafe",
  background: "#ffffff",
} as const;

export const spacing = { s: 8, m: 16, l: 24 } as const;

/** The smallest touch target: 48 dp on Android, 44 pt on iOS. One number that satisfies both. */
export const MIN_TARGET = 48;

/** From this width (points) the layout is a tablet's: two columns, and content no wider than MAX_CONTENT. */
export const TABLET_WIDTH = 768;
export const MAX_CONTENT = 640;
