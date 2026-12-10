# Tokens, secrets and what the bundle makes public

## What is public

**Everything in the app bundle can be read by anyone who installs the app.** An APK or IPA is a zip: the JavaScript is
in it (Hermes bytecode decompiles), and so is every constant. That includes `EXPO_PUBLIC_*` variables, which Expo inlines
at build time, `expo-constants` values from `app.json` (`extra`), and any key written in source. So:

- **No secret in the client:** no API secret, no service token, no signing key, no database URL with a password. A key that
  must exist on the phone (a maps key, an analytics id) is a public identifier restricted on the provider's side to this
  app's bundle id and package name.
- **`EXPO_PUBLIC_API_BASE_URL` is a URL, not a secret.** The mock scenarios (`EXPO_PUBLIC_MOCK_SCENARIO`) are for development:
  a release build for users has no mock.
- The `x-internal-service-token` header is server-to-server only and never reaches a phone ([api-client](../../ts-code/references/api-client.md)).
- Files named `.env*.local` stay out of git (the template ignores them); a secret needed at build time is a CI secret, not a
  tracked file.

## The session token

A user's token or refresh token is the one secret an app legitimately holds. It lives in `expo-secure-store` only:
the iOS Keychain and Android's Keystore-backed storage, encrypted at rest.

```ts
await SecureStore.setItemAsync("session_token", token, { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY });
```

- **Never `AsyncStorage`, `MMKV` without encryption, a file, a Redux or Zustand persist, or a query cache that persists:**
  they are plain files a backup or a rooted device reads. ESLint fails an import of AsyncStorage in the template
  (`no-restricted-imports`), with the way to do it right in the message.
- **Never in a log, an error report, a screenshot, a deep link or a route parameter.** A test of a login screen checks that
  the token appears in no `console` call (`no-console` is an error) and no screen text.
- The client reads it **per request** (`createClient(..., getToken)`), so signing out takes effect at once; sign-out deletes
  it. A 401 deletes it and shows the sign-in screen.
- The store is small (a token, not data) and its values are strings; the first read can be slow, so read it where it is
  needed (the client) and do not block the first render on it.
- A secure-store read can fail (a locked device, a keychain not available yet): the template's client treats that as "no
  token" instead of failing a call that needs none. On an iOS simulator it fails for an app that is not signed, so build
  with mobile-build, which signs ad hoc.
- A secure-store value can outlive an app reinstall on iOS: sign out on first launch after install if that matters.

## Login

A login screen takes the password in a `TextInput` with `secureTextEntry`, `textContentType="password"` and
`autoComplete="current-password"`, sends it once over HTTPS, and keeps nothing: not in state after the call, not in the query
cache. Test passwords come from the environment (mobile-testing's `secret` step), never from the plan file or the source.
A production login is not tested from here: mobile-testing refuses production.

## Review checklist

`grep -rn "AsyncStorage\|console\.\|EXPO_PUBLIC_" src app`: each hit is a token in plain storage, a log line, or a public
variable to justify. A new `EXPO_PUBLIC_` name is asked: "could this be read by a stranger and do harm?"
