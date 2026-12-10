import { StyleSheet, Text, View } from "react-native";

import { colors, spacing } from "./theme";

/** A message the user must see. `danger` has the alert role, so a screen reader announces it when it appears. */
export function Notice({ text, tone = "info" }: { text: string; tone?: "info" | "danger" }) {
  return (
    <View accessible accessibilityRole={tone === "danger" ? "alert" : undefined} style={[styles.box, tone === "danger" && styles.danger]}>
      <Text style={[styles.text, tone === "danger" && styles.dangerText]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  box: { padding: spacing.m, borderRadius: 8, backgroundColor: colors.infoBackground },
  danger: { backgroundColor: colors.dangerBackground },
  text: { fontSize: 16, color: colors.info },
  dangerText: { color: colors.danger },
});
