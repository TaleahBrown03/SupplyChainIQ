// ESLint flat config: recommended JS + TypeScript rules, React hooks rules,
// and the Vite fast-refresh check. Run with `npm run lint`.
import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import { defineConfig, globalIgnores } from "eslint/config";
import globals from "globals";
import tseslint from "typescript-eslint";

export default defineConfig([
  globalIgnores(["dist"]),
  {
    files: ["**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      ecmaVersion: 2022,
      globals: globals.browser,
    },
    rules: {
      // These files deliberately export a constant or hook next to their
      // component (shadcn's *Variants, the settings context, the chart
      // palette). Editing them does a full page reload instead of a hot swap.
      "react-refresh/only-export-components": ["error", {
        allowConstantExport: true,
        allowExportNames: ["badgeVariants", "buttonVariants", "useSettings", "DEFAULT_SETTINGS",
                           "CHART", "axisProps"],
      }],
      // Only matters with the React Compiler, which this app doesn't use.
      "react-hooks/incompatible-library": "off",
    },
  },
]);
