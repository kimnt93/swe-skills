## Architecture & Planning (`<ID>` — Priority: Low)

### Code analysis <!-- needs code -->
- `<file:line or symbol>`: <what it does today, what is reused and what is missing>

### Core design decision
<the design in a few sentences, and the contracts that must not drift>

**Stack:** <languages, libraries, storage; each new dependency and why, or no new dependency>
**Rejected:** <the other approach and why it lost>

### Logic rules <!-- optional -->
| Rule ID | Rule | Source | Allowed | Refused | Check | Package |
|---|---|---|---|---|---|---|
| `<AREA>-R1` | <one promise in plain words, for risky logic only (the logic-proof skill)> | <document and paragraph, or issue> | <a case with numbers> | <a case with numbers> | <property; + Lean or TLA+> | `<ID>a` |

### Planned Packages (split into child cards when promoted)
1. **`<ID>a` (<Backend title>):** <files, functions, routes, schemas, formulas, its own unit and functional tests>
2. **`<ID>b` (<Web title>):** <files, screens, strings>

### Risks & Gates <!-- needs code -->
- **<risk>:** <response>
- **Gates:** `<command that must pass>` + <the review required>

### Decisions <!-- optional -->
1. <the choice>: <the option taken, the recommended one>. Reason: <why>.

### Open Questions <!-- optional -->
1. <only what the asking rule lists under Still ask>. Recommendation: <one>.

Created: <author>
