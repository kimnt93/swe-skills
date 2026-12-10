import { useWindowDimensions } from "react-native";

import { TABLET_WIDTH } from "./theme";

/** Phone or tablet layout from the window, not from the device model: a split-screen tablet is a phone-sized window. */
export function useLayout() {
  const { width } = useWindowDimensions();
  const tablet = width >= TABLET_WIDTH;
  return { tablet, columns: tablet ? 2 : 1 };
}
