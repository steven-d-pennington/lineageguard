import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, it } from "vitest";

const css = readFileSync(resolve(import.meta.dirname, "globals.css"), "utf8");

it("protects narrow evidence layouts and disables motion under reduced-motion preferences", () => {
  expect(css).toMatch(/grid-template-columns:\s*minmax\(0,\s*1fr\)/);
  expect(css).toMatch(/min-width:\s*0/);
  expect(css).toMatch(/\.migration-editor textarea\s*\{[^}]*overflow-wrap:\s*anywhere/);
  expect(css).not.toMatch(/\.environment i\s*\{/);
  expect(css).toMatch(/@media \(max-width:\s*720px\)[\s\S]*grid-template-columns:\s*1fr/);
  expect(css).toMatch(/@media \(prefers-reduced-motion:\s*reduce\)[\s\S]*animation:\s*none/);
});
