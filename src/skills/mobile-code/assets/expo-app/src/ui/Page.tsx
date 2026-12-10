import type { ReactNode } from "react";
import { StyleSheet, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { colors, MAX_CONTENT, spacing } from "./theme";

/** The screen's frame: the header handles the top inset, this handles the sides and the bottom (the home indicator,
 *  a tablet's rounded corners), and keeps the content to a readable width on a tablet. */
export function Page({ children }: { children: ReactNode }) {
  return (
    <SafeAreaView edges={["left", "right", "bottom"]} style={styles.safe}>
      <View style={styles.content}>{children}</View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.background, alignItems: "center" },
  content: { flex: 1, width: "100%", maxWidth: MAX_CONTENT, paddingHorizontal: spacing.m },
});
