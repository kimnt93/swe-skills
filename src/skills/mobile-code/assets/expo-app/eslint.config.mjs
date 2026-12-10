import js from "@eslint/js";
import expo from "eslint-config-expo/flat.js";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "android", "ios", ".expo", "src/api/schema.d.ts"] },
  js.configs.recommended,
  ...tseslint.configs.strict,
  ...expo,
  reactHooks.configs.flat.recommended,
  {
    rules: {
      "no-console": "error",
      // TypeScript already fails an import that does not resolve, and the resolver plugin cannot load next to TypeScript 6
      "import/no-unresolved": "off",
      "import/namespace": "off",
      "import/no-duplicates": "off",
      "import/no-named-as-default": "off",
      "import/no-named-as-default-member": "off",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": ["error", { "ts-expect-error": "allow-with-description" }],
      // a token in AsyncStorage is readable by anyone with the device's files: tokens go to the secure store
      "no-restricted-imports": ["error", {
        paths: [{
          name: "@react-native-async-storage/async-storage",
          message: "Tokens and anything secret go to expo-secure-store through src/storage/token.ts.",
        }],
      }],
    },
  },
);
