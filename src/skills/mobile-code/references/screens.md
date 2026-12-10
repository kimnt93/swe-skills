# Screens, navigation and layout

## Routes (expo-router)

- A file in `app/` is a route: `app/index.tsx` is `/`, `app/quote.tsx` is `/quote`, `app/item/[id].tsx` is `/item/42`.
  `app/_layout.tsx` holds what every screen shares: the providers (query client, safe area) and the `Stack`.
- **Keep route files thin:** `app/quote.tsx` renders `src/screens/QuoteScreen.tsx`. Screens take no router in their
  props and are tested without one; only the few that navigate call `useRouter()`.
- **Navigate with a path:** `router.push("/quote")`, `<Link href="/item/42">`. Parameters arrive with
  `useLocalSearchParams()` as strings: parse and validate them, never trust them as numbers.
- **Deep links** come with the file names: set `scheme` in `app.json` and `quoteshop://quote` opens `/quote`; a universal
  or app link (an `https://` URL) needs the owner's domain and a signed association file, so stop and ask. A screen that a
  link can open must work without the screens before it (its own loading and error states, no state passed through
  navigation). The template tests this with `initialUrl: "/quote"`.
- A not-found route is `app/+not-found.tsx`: add one before release.

## Phone and tablet

- **Layout follows the window:** `useWindowDimensions()` (the template's `useLayout()`), not the device model. A tablet in
  split view is a phone-sized window; a phone can rotate to tablet width. From 768 pt the template uses two columns and
  caps the content at 640 pt so a line stays readable.
- **`numColumns` change needs a new `key`** on the `FlatList`, or React Native throws.
- Set `"orientation": "default"` in `app.json` (both orientations) unless the design says otherwise, and look at both.
- **Safe areas:** the `Stack` header takes the top inset; the screen frame (`Page`) takes the sides and the bottom with
  `SafeAreaView` from `react-native-safe-area-context` (the React Native one is iOS-only and deprecated). Content under the
  notch, the home indicator or a rounded tablet corner is a bug. The root has one `SafeAreaProvider`. A scrolling list or form gets `contentInsetAdjustmentBehavior="automatic"`:
  recent iOS draws a translucent header over the content, and without it the first row starts underneath.

## The keyboard

The keyboard covers the lower part of the screen (about 300 pt on a phone, a docked block on a tablet). On iOS a button
under it cannot be tapped, and automated tests report it as covered. So:

- A form screen **scrolls**: `ScrollView` with `keyboardShouldPersistTaps="handled"` (a tap on a button works while a
  field has focus), `keyboardDismissMode="on-drag"` and, on iOS, `automaticallyAdjustKeyboardInsets`. Android resizes the
  window itself. The template's `FormScreen` does all of it.
- **Put the primary action where the keyboard does not cover it,** or give the last field `returnKeyType="done"` with
  `onSubmitEditing` that submits. A number pad has no return key: do not make a number field the last one without a button
  above the keyboard. On an iPad the number pad also floats over the form, next to the field, and a test finds the
  button under it covered. The template's quantity field therefore uses `numbers-and-punctuation` with
  `returnKeyType="done"` on iOS; the real fix for a long form is the button above the keyboard.
- Show an error next to its field (`accessibilityLiveRegion="polite"`), not in a toast the keyboard hides.
- Look at the form with the keyboard open on a small phone and a tablet. mobile-testing's screenshots show it.

## Touch targets

A control's touch area is at least **48 dp** (Android) and **44 pt** (iOS): `minHeight: 48` on a button or input, and
`hitSlop` for a small icon. Space neighbours so two targets do not overlap. The template's `Button` and `Field` do this,
with a test that fails below 44.

## Accessibility, and how tests find controls

One set of properties serves screen readers (VoiceOver, TalkBack) and mobile-testing:

| What | Set | mobile-testing selector |
|---|---|---|
| a button or tappable row | `accessibilityRole="button"` and `accessibilityLabel` = the visible text | `role=button label="Get quote"` |
| a text input | `accessibilityLabel` = its visible label, and a `testID` | `id="quantity"` (the test id) |
| a heading | `accessibilityRole="header"` | text |
| an error that appears | `accessibilityRole="alert"` (`accessible`) | text |
| a loading spinner | `accessibilityLabel="Loading prices"` | label |
| a state (busy, disabled, selected) | `accessibilityState` | |
| a decorative image | `accessible={false}` | |

- **Find an input by `id`, not by its label:** an input's text is its content, so a label query finds the wrong thing
  once something is typed. `testID` is not shown to users and is stable across translations.
- **A button and its inner text can both match a label:** the plan adds `role=button`.
- **Never encode state in colour alone;** keep text at 4.5:1 contrast; support Dynamic Type and font scaling (no fixed
  heights on text); respect reduced motion (`AccessibilityInfo.isReduceMotionEnabled()`).
- Test by role in Testing Library (`getByRole("button", { name })`): a control that cannot be found that way is not
  accessible.

## Long lists

`FlatList` (virtualised), never `.map()` in a `ScrollView`, for more than a screenful. Give it a stable `keyExtractor`,
a cheap `renderItem` (memoise rows, no inline objects that change each render), `getItemLayout` when rows have a fixed
height, and an empty-state `ListEmptyComponent`. Never nest a `FlatList` in a `ScrollView` of the same direction: put the
rest of the screen in `ListHeaderComponent` and `ListFooterComponent`, as the template does. See [data](data.md) for paging.

## Porting a merged design

When a design PR is merged, build the screens from it with
[design-handoff](../../design-handoff/SKILL.md)'s notes on React Native
([porting](../../design-handoff/references/porting.md#phones-react-native)): the tokens move as they are, the primitives
(`Screen`, `Button`, `Text`, `List`, `Notice`) are rewritten with native components and the same props, the views and
reducers move unchanged, and the flows become a mobile-testing plan. The template's `src/ui` already has `Page`, `Button`,
`Field` and `Notice` with the roles above: start there.
