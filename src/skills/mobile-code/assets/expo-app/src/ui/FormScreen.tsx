import type { ReactNode } from "react";
import { ScrollView, StyleSheet } from "react-native";

import { Page } from "./Page";
import { spacing } from "./theme";

/** A screen with fields. The keyboard must never leave a control out of reach:
 *  the content scrolls, a tap on a button while a field has focus still lands (`handled`), dragging closes the keyboard,
 *  and iOS adds the keyboard's height to the scroll insets itself (Android resizes the window). */
export function FormScreen({ children }: { children: ReactNode }) {
  return (
    <Page>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode="on-drag"
        automaticallyAdjustKeyboardInsets
        contentInsetAdjustmentBehavior="automatic"
        contentContainerStyle={styles.content}
      >
        {children}
      </ScrollView>
    </Page>
  );
}

const styles = StyleSheet.create({ content: { paddingVertical: spacing.m, gap: spacing.m } });
