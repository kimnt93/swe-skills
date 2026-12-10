import { ActivityIndicator, Pressable, StyleSheet, Text } from "react-native";

import { colors, MIN_TARGET, spacing } from "./theme";

interface Props {
  label: string;
  onPress: () => void;
  busy?: boolean;
  disabled?: boolean;
  testID?: string;
}

/** The accessible name is the visible label: screen readers read it, and mobile-testing finds the button by it. */
export function Button({ label, onPress, busy = false, disabled = false, testID }: Props) {
  const off = disabled || busy;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityState={{ disabled: off, busy }}
      disabled={off}
      onPress={onPress}
      testID={testID}
      hitSlop={8}
      style={({ pressed }) => [styles.button, pressed && styles.pressed, off && styles.off]}
    >
      {busy ? <ActivityIndicator color={colors.onPrimary} /> : <Text style={styles.text}>{label}</Text>}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    minHeight: MIN_TARGET,
    paddingHorizontal: spacing.m,
    borderRadius: 8,
    backgroundColor: colors.primary,
    alignItems: "center",
    justifyContent: "center",
  },
  pressed: { opacity: 0.8 },
  off: { opacity: 0.5 },
  text: { color: colors.onPrimary, fontSize: 17, fontWeight: "600" },
});
