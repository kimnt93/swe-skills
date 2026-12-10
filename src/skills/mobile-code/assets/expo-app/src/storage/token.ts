// The session token lives in the platform's secure store (the iOS Keychain, Android's Keystore-backed storage) and
// nowhere else: not AsyncStorage, not a log line, not a screen. ESLint forbids importing AsyncStorage.
import * as SecureStore from "expo-secure-store";

const KEY = "session_token";
const OPTIONS: SecureStore.SecureStoreOptions = { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY };

export function saveToken(token: string): Promise<void> {
  return SecureStore.setItemAsync(KEY, token, OPTIONS);
}

export function readToken(): Promise<string | null> {
  return SecureStore.getItemAsync(KEY, OPTIONS);
}

export function clearToken(): Promise<void> {
  return SecureStore.deleteItemAsync(KEY, OPTIONS);
}
