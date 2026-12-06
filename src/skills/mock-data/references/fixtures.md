# Fixtures

## A seeded faker

```ts
import { Faker, base, en } from "@faker-js/faker";
import design from "../../design.json";

export const NOW = new Date(design.now);

export function createFaker(seed: number): Faker {
  const faker = new Faker({ locale: [en, base] });
  faker.seed(seed);
  faker.setDefaultRefDate(NOW); // past and recent dates count back from the design's now
  return faker;
}
```

- **One faker per set,** created with that set's seed: a set never shifts because another one drew more values.
- **Never `Math.random()` or `new Date()`** in data; the only clock is `NOW` (and the mock API's clock, which starts
  there).
- **Pin the faker's version** (exact, in `package.json`) and pin the first values of the ready set in a test: an
  upgrade that changes the data fails the test before it changes every screenshot unseen.

## Builders

A builder per contract type returns a complete, valid value; the sets are made of builders.

- **Derived values are computed, not drawn:** a total is the sum of its lines in minor units, an item count is the sum
  of quantities, `updated_at` is at or after `created_at`. Test it for every set.
- **Distributions like a real day:** statuses weighted (`faker.helpers.weightedArrayElement`), amounts in a plausible
  range, times spread before `now`, newest first when the API sorts that way.
- **Readable ids:** numbers a person can say (`#10024`) when the product shows them.

## The named sets

| Set | Size | For |
|---|---|---|
| ready | a screenful and a bit (24 rows) | `ready`, `realtime`, the prototype's normal day; every status present |
| empty | none | `empty` |
| edge cases | one item per case | proving the layout holds; also the first page of `large` |
| large | the most the API returns (2,000) | `large`: paging, counts with separators, performance |

## Edge cases

Each is one item, so its screenshot shows what breaks:

- a very long name and e-mail, and a name with no space to break at;
- right-to-left (Arabic, Hebrew) and CJK names, mixed with left-to-right text in one row;
- a zero amount and the largest amount the API allows (`9999999990.00`), negative where the API has refunds;
- an item with 40 lines, a long note and a long address; one with no note (`null`);
- the oldest and the newest times the screen shows, and one exactly at `now`.

Put them at the front of the large set, so the first page (and its screenshot) has all of them.
