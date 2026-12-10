import { StyleSheet, Text, TextInput, type TextInputProps, View } from "react-native";

import { colors, MIN_TARGET, spacing } from "./theme";

interface Props extends Pick<TextInputProps, "keyboardType" | "autoCapitalize" | "returnKeyType" | "onSubmitEditing"> {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  testID: string;
  error?: string | undefined;
}

/** A labelled input. The label is the accessible name; `testID` is the stable id a test finds it by. */
export function Field({ label, value, onChangeText, testID, error, ...input }: Props) {
  return (
    <View style={styles.field}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        {...input}
        accessibilityLabel={label}
        testID={testID}
        value={value}
        onChangeText={onChangeText}
        style={[styles.input, error ? styles.invalid : null]}
      />
      {error ? <Text style={styles.error} accessibilityLiveRegion="polite">{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  field: { gap: 4 },
  label: { fontSize: 16, color: colors.text },
  input: {
    minHeight: MIN_TARGET,
    paddingHorizontal: spacing.m,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: 8,
    fontSize: 17,
    color: colors.text,
  },
  invalid: { borderColor: colors.danger },
  error: { color: colors.danger, fontSize: 14 },
});
