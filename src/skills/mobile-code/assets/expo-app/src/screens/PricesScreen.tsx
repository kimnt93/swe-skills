import { useRouter } from "expo-router";
import { ActivityIndicator, FlatList, StyleSheet, Text, View } from "react-native";

import { useProducts, useSignedIn, useSignIn, useSignOut } from "../api/hooks";
import type { Product } from "../api/models";
import { showMoney } from "../lib/money";
import { Button } from "../ui/Button";
import { describeError } from "../ui/errors";
import { Notice } from "../ui/Notice";
import { Page } from "../ui/Page";
import { colors, spacing } from "../ui/theme";
import { useLayout } from "../ui/useLayout";

function SessionBar() {
  const signedIn = useSignedIn();
  const signIn = useSignIn();
  const signOut = useSignOut();
  if (signedIn.data) {
    return (
      <View style={styles.session}>
        <Text style={styles.sessionText}>Signed in</Text>
        <Button label="Sign out" onPress={() => signOut.mutate()} busy={signOut.isPending} testID="sign-out" />
      </View>
    );
  }
  return <Button label="Sign in" onPress={() => signIn.mutate()} busy={signIn.isPending} testID="sign-in" />;
}

function Row({ product }: { product: Product }) {
  return (
    <View style={styles.row} accessible accessibilityLabel={`${product.name}, ${showMoney(product.price, product.currency)}`}>
      <Text style={styles.name}>{product.name}</Text>
      <Text style={styles.price}>{showMoney(product.price, product.currency)}</Text>
    </View>
  );
}

/** The prices: loading, error with a retry when it is worth one, offline, and ready. */
export function PricesScreen() {
  const products = useProducts();
  const router = useRouter();
  const { columns } = useLayout();

  if (products.isPending) {
    return (
      <Page>
        {products.fetchStatus === "paused" ? (
          <Notice text="You are offline. The prices load when the connection is back." />
        ) : (
          <View style={styles.center}>
            <ActivityIndicator accessibilityLabel="Loading prices" size="large" />
          </View>
        )}
      </Page>
    );
  }
  if (products.isError) {
    const { text, retryable } = describeError(products.error);
    return (
      <Page>
        <View style={styles.center}>
          <Notice tone="danger" text={text} />
          {retryable ? <Button label="Try again" onPress={() => void products.refetch()} testID="retry" /> : null}
        </View>
      </Page>
    );
  }
  return (
    <Page>
      <FlatList
        key={columns}
        data={products.data}
        numColumns={columns}
        keyExtractor={(product) => product.id}
        renderItem={({ item }) => <Row product={item} />}
        columnWrapperStyle={columns > 1 ? styles.columns : undefined}
        contentInsetAdjustmentBehavior="automatic"
        contentContainerStyle={styles.list}
        ListHeaderComponent={<Text accessibilityRole="header" style={styles.heading}>Prices</Text>}
        ListFooterComponent={
          <View style={styles.footer}>
            <Button label="Get a quote" onPress={() => router.push("/quote")} testID="get-a-quote" />
            <SessionBar />
          </View>
        }
      />
    </Page>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, justifyContent: "center", gap: spacing.m },
  list: { paddingVertical: spacing.m, gap: spacing.s },
  columns: { gap: spacing.s },
  heading: { fontSize: 28, fontWeight: "700", color: colors.text, marginBottom: spacing.s },
  row: { flex: 1, padding: spacing.m, borderWidth: 1, borderColor: colors.border, borderRadius: 8, gap: 4 },
  name: { fontSize: 18, fontWeight: "600", color: colors.text },
  price: { fontSize: 16, color: colors.muted },
  footer: { gap: spacing.m, marginTop: spacing.m },
  session: { gap: spacing.s },
  sessionText: { fontSize: 16, color: colors.text },
});
