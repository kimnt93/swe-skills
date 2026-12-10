import * as SecureStore from "expo-secure-store";

import { clearToken, readToken, saveToken } from "./token";

jest.mock("expo-secure-store", () => {
  const items = new Map<string, string>();
  return {
    WHEN_UNLOCKED_THIS_DEVICE_ONLY: 6,
    setItemAsync: jest.fn(async (key: string, value: string) => void items.set(key, value)),
    getItemAsync: jest.fn(async (key: string) => items.get(key) ?? null),
    deleteItemAsync: jest.fn(async (key: string) => void items.delete(key)),
  };
});

test("the token is saved to the secure store, readable only while the device is unlocked and never copied to a backup", async () => {
  await saveToken("t0k3n");
  expect(SecureStore.setItemAsync).toHaveBeenCalledWith("session_token", "t0k3n", { keychainAccessible: 6 });
  await expect(readToken()).resolves.toBe("t0k3n");
});

test("signing out deletes it", async () => {
  await saveToken("t0k3n");
  await clearToken();
  await expect(readToken()).resolves.toBeNull();
});
