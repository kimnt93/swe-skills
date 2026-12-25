# mock-data

You get invented data that looks real and is the same in every run, with a fake API that serves it.
Loading, errors, slow answers, large lists and live updates can each be shown on purpose.

**Use it when:** a design, a prototype or a frontend needs data before its API exists. For the screens themselves use `ui-design`; for the rules of the real API use `api-contract`.

**Ask for it like this:** "Make mock data for the orders screen, with an empty list and an error" or "Fake the live price feed so that we can build the page now", or run `/swe:mock-data`.

**In this folder:**
- `references/`: the data contract, the sets of data, and the fake API with live updates. The code to copy is in the template of the ui-design skill.
