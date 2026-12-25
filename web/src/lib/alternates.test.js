import test from "node:test";
import assert from "node:assert/strict";
import { withAlternates } from "./alternates.js";

test("links to the translation only when it is published", () => {
  const items = [{ topic_id: "a" }, { topic_id: "b" }];
  const out = withAlternates(items, [{ topic_id: "b" }, { topic_id: "c" }], "/en/blog");
  assert.deepEqual(out, [
    { item: items[0], alt: null },
    { item: items[1], alt: "/en/blog/b" },
  ]);
});
