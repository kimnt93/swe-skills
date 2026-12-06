// The design tokens: the only file where a raw color, size, font or time is written. Base scales
// first, then the theme: what each color is for. The web reads them as CSS custom properties (css.ts);
// React Native imports this file as it is (a number is px on the web and dp on a phone).

export const space = { 0: 0, 1: 4, 2: 8, 3: 12, 4: 16, 5: 24, 6: 32, 7: 48 } as const;
export const radius = { sm: 4, md: 8, lg: 12, pill: 999 } as const;
export const borderWidth = { thin: 1, focus: 2 } as const;
export const fontSize = { xs: 12, sm: 14, md: 16, lg: 20, xl: 24, xxl: 32 } as const;
export const fontWeight = { regular: 400, medium: 500, bold: 700 } as const;
export const lineHeight = { tight: 1.25, normal: 1.5 } as const;
export const fontFamily = {
  sans: 'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", sans-serif',
  mono: 'ui-monospace, "SF Mono", Menlo, Consolas, monospace',
} as const;
export const duration = { fast: 120, normal: 200 } as const;
// The smallest control: 24 everywhere (WCAG 2.5.8), 44 on a touch screen.
export const target = { min: 24, touch: 44 } as const;
// CSS cannot read a variable in @media or @container: the CSS writes these same numbers.
export const breakpoint = { tablet: 600, desktop: 1024 } as const;
export const layout = { content: 1200 } as const;

const palette = {
  white: "#ffffff",
  gray50: "#f6f7f9",
  gray100: "#eceef2",
  gray200: "#d9dde3",
  gray500: "#6f7887",
  gray600: "#555e6b",
  gray900: "#14181f",
  blue50: "#eaf1fd",
  blue600: "#1f5fd1",
  blue700: "#174bab",
  green50: "#e8f5ec",
  green700: "#1d6b3a",
  amber50: "#fdf3e1",
  amber800: "#7a4b00",
  red50: "#fdecea",
  red700: "#b42318",
} as const;

export interface ColorTheme {
  bg: { canvas: string; surface: string; sunken: string; highlight: string };
  text: { default: string; muted: string; onAction: string; link: string };
  border: { default: string; strong: string; focus: string };
  action: { primary: string; primaryActive: string; secondary: string; secondaryActive: string };
  status: {
    success: string;
    successBg: string;
    warning: string;
    warningBg: string;
    danger: string;
    dangerBg: string;
    info: string;
    infoBg: string;
  };
}

// The first theme is the default. Another one (dark) is an object of the same type, added here and
// captured in the screenshots as well.
export const themes = {
  light: {
    bg: { canvas: palette.gray50, surface: palette.white, sunken: palette.gray100, highlight: palette.blue50 },
    text: { default: palette.gray900, muted: palette.gray600, onAction: palette.white, link: palette.blue700 },
    border: { default: palette.gray200, strong: palette.gray500, focus: palette.blue600 },
    action: {
      primary: palette.blue600,
      primaryActive: palette.blue700,
      secondary: palette.gray100,
      secondaryActive: palette.gray200,
    },
    status: {
      success: palette.green700,
      successBg: palette.green50,
      warning: palette.amber800,
      warningBg: palette.amber50,
      danger: palette.red700,
      dangerBg: palette.red50,
      info: palette.blue700,
      infoBg: palette.blue50,
    },
  },
} satisfies Record<string, ColorTheme>;
