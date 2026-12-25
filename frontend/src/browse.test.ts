import { expect, test } from "vitest";
import { activeFilters, change, clearFilters, laptopAddress, screen, chosenScreen, switchCurrency,
  toggle } from "./browse";
import { route } from "./router";

test("changing a filter goes back to page 1, changing the page keeps the filters", () => {
  expect(change("brand=HP&page=4", "ram_min", "16")).toBe("brand=HP&ram_min=16");
  expect(change("brand=HP&page=4", "page", "5")).toBe("brand=HP&page=5");
  expect(change("brand=HP&ram_min=16", "ram_min", "")).toBe("brand=HP");
});

test("a brand can be added and taken away", () => {
  const two = toggle("brand=HP", "brand", "A & B");
  expect(new URLSearchParams(two).getAll("brand")).toEqual(["HP", "A & B"]);
  expect(toggle(two, "brand", "HP")).toBe("brand=A+%26+B");
});

test("switching the currency keeps the same amount of money", () => {
  const taka = switchCurrency("price_max=1000&brand=HP", "bdt", 122);
  expect(new URLSearchParams(taka).get("price_max")).toBe("122000");
  expect(new URLSearchParams(switchCurrency(taka, "usd", 122)).get("price_max")).toBe("1000");
  expect(switchCurrency(taka, "bdt", 122)).toBe(taka);
});

test("every tag removes only its own filter", () => {
  const query = "brand=HP&brand=Dell&price_max=900&screen_min=14&screen_max=14.9&touch=true&sort=price";
  const tags = activeFilters(query, null);
  expect(tags.map((t) => t.label)).toEqual(["Up to $900", "HP", "Dell", "14 to 14.9 inches", "Touchscreen"]);
  expect(tags[1]?.without).not.toContain("HP");
  expect(tags[1]?.without).toContain("brand=Dell");
  expect(tags[3]?.without).not.toContain("screen");
  for (const tag of tags) expect(activeFilters(tag.without, null)).toHaveLength(4);
  expect(clearFilters(query)).toBe("sort=price");
});

test("screen sizes", () => {
  expect(chosenScreen(screen("screen_max=13.9", "17 inches and more"))).toBe("17 inches and more");
  expect(screen("screen_min=17", "")).toBe("");
  expect(chosenScreen("")).toBe("");
  expect(activeFilters("screen_min=12", null)[0]?.label).toBe("12 inches or more");
});

test("addresses", () => {
  expect(route("/")).toEqual({ page: "chat" });
  expect(route("/laptops?brand=HP&q=a?b")).toEqual({ page: "browse", query: "brand=HP&q=a?b" });
  expect(route("/laptops/12?use=gaming")).toEqual({ page: "laptop", id: "12", query: "use=gaming" });
  expect(route("/laptops/abc").page).toBe("missing");
  expect(laptopAddress(5, "brand=HP&use=gaming&page=3")).toBe("/laptops/5?use=gaming");
});
