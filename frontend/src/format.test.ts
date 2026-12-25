import { expect, test } from "vitest";
import { EMPTY, type ChatState } from "./api";
import { bold, isEmpty, storage, tags } from "./format";

const state: ChatState = {
  ...EMPTY, use: "gaming", text: "quiet",
  filters: [
    { field: "price_usd", op: "<=", value: 900, label: "Price up to $900", source: "" },
    { field: "brand", op: "in", value: ["HP"], label: "Brand: HP", source: "" },
  ],
};

test("every condition has a tag that removes only itself", () => {
  const all = tags(state);
  expect(all.map((t) => t.label)).toEqual(
    ["For gaming", "Price up to $900", "Brand: HP", "Reviews mention: quiet"]);
  expect(all[1]?.without.filters.map((f) => f.label)).toEqual(["Brand: HP"]);
  expect(all[1]?.without.use).toBe("gaming");
  expect(all[3]?.without.text).toBe("");
  expect(state.filters).toHaveLength(2);
});

test("a search without conditions is empty", () => {
  expect(isEmpty(EMPTY)).toBe(true);
  expect(isEmpty(state)).toBe(false);
});

test("bold text is split, and HTML stays plain text", () => {
  expect(bold("Pick **A <b>** now")).toEqual([
    { part: "Pick ", strong: false }, { part: "A <b>", strong: true }, { part: " now", strong: false }]);
});

test("unknown storage is never shown as a number", () => {
  expect(storage(null)).toBe("Not known");
  expect(storage(512)).toBe("512 GB");
  expect(storage(1024)).toBe("1 TB");
});
