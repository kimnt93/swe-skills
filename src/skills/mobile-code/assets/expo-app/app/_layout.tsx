import { QueryClientProvider } from "@tanstack/react-query";
import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { createQueryClient, watchDevice } from "../src/query";

export default function RootLayout() {
  const [client] = useState(createQueryClient);
  useEffect(() => watchDevice(), []);
  return (
    <SafeAreaProvider>
      <QueryClientProvider client={client}>
        <StatusBar style="dark" />
        <Stack>
          <Stack.Screen name="index" options={{ title: "Quote shop" }} />
          <Stack.Screen name="quote" options={{ title: "Quote" }} />
        </Stack>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}
