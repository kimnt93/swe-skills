// React Query knows nothing about a phone's lifecycle until it is told: the app coming back to the foreground
// refetches stale data, and a lost connection pauses queries (they resume on reconnect) instead of failing them.
import NetInfo from "@react-native-community/netinfo";
import { focusManager, onlineManager, QueryClient } from "@tanstack/react-query";
import { AppState, type AppStateStatus, Platform } from "react-native";

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { refetchOnReconnect: true, refetchOnWindowFocus: true } },
  });
}

/** Wire foreground and connectivity into React Query. Returns the function that unwires them. */
export function watchDevice(): () => void {
  const appState = AppState.addEventListener("change", (status: AppStateStatus) => {
    if (Platform.OS !== "web") focusManager.setFocused(status === "active");
  });
  const net = NetInfo.addEventListener((state) => {
    onlineManager.setOnline(state.isConnected !== false && state.isInternetReachable !== false);
  });
  return () => {
    appState.remove();
    net();
  };
}
