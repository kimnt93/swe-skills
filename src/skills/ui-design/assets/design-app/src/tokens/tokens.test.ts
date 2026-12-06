import { tokensCss } from "./css";
import { themes, type ColorTheme } from "./tokens";

// Contrast is a property of the tokens, so it is tested here once instead of on every screen.

function luminance(hex: string): number {
  const channels = [1, 3, 5].map((at) => Number.parseInt(hex.slice(at, at + 2), 16) / 255);
  const [r = 0, g = 0, b = 0] = channels.map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [light, dark] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return ((light ?? 0) + 0.05) / ((dark ?? 0) + 0.05);
}

function pairs(t: ColorTheme): [string, string, string, number][] {
  return [
    ["text on canvas", t.text.default, t.bg.canvas, 4.5],
    ["text on surface", t.text.default, t.bg.surface, 4.5],
    ["text on highlight", t.text.default, t.bg.highlight, 4.5],
    ["muted text on canvas", t.text.muted, t.bg.canvas, 4.5],
    ["muted text on surface", t.text.muted, t.bg.surface, 4.5],
    ["muted text on highlight", t.text.muted, t.bg.highlight, 4.5],
    ["link on surface", t.text.link, t.bg.surface, 4.5],
    ["action text on primary", t.text.onAction, t.action.primary, 4.5],
    ["action text on pressed primary", t.text.onAction, t.action.primaryActive, 4.5],
    ["text on secondary", t.text.default, t.action.secondary, 4.5],
    ["success badge", t.status.success, t.status.successBg, 4.5],
    ["warning badge", t.status.warning, t.status.warningBg, 4.5],
    ["danger badge", t.status.danger, t.status.dangerBg, 4.5],
    ["info badge", t.status.info, t.status.infoBg, 4.5],
    ["focus ring on canvas", t.border.focus, t.bg.canvas, 3],
    ["focus ring on surface", t.border.focus, t.bg.surface, 3],
    ["control border on surface", t.border.strong, t.bg.surface, 3],
  ];
}

describe.each(Object.entries(themes))("the %s theme", (_name, theme) => {
  it.each(pairs(theme))("%s reaches the WCAG AA contrast", (_label, foreground, background, minimum) => {
    expect(contrast(foreground, background)).toBeGreaterThanOrEqual(minimum);
  });
});

it("every var() in the CSS names a token", () => {
  const defined = new Set([...tokensCss().matchAll(/--([a-z0-9-]+):/g)].map((match) => match[1]));
  const sheets = import.meta.glob<string>("../**/*.css", { query: "?raw", import: "default", eager: true });
  const missing = Object.entries(sheets).flatMap(([file, text]) =>
    [...text.matchAll(/var\(--([a-z0-9-]+)/g)]
      .map((match) => match[1])
      .filter((name) => name !== undefined && !defined.has(name))
      .map((name) => `${file}: --${name}`),
  );
  expect(missing).toEqual([]);
});
