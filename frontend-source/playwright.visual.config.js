// Visual baseline for CSS refactors: `npm run test:visual:update` records the screens, `npm run test:visual`
// compares them. Snapshots live in ../docs (not committed): a baseline belongs to one machine and font set.
import { defineConfig } from "@playwright/test";
import base from "./playwright.config.js";
export default defineConfig({
  ...base,
  testDir: "./visual-tests",
  reporter: [["list"]],
  outputDir: "../docs/ui-visual-artifacts",
  snapshotPathTemplate: "../docs/ui-visual-baseline/{arg}{ext}",
  expect: {
    toHaveScreenshot: {
      animations: "disabled",
      caret: "hide",
      maxDiffPixelRatio: 0.002,
      threshold: 0.15,
    },
  },
  webServer: {
    ...base.webServer,
    command:
      "node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5178 --strictPort",
  },
});
