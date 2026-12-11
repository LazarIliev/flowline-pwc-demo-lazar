# Convert what the XML does, not what the author meant

The converter reproduces what PowerCenter would compute from the XML, even where that looks like a bug, and emits a conversion warning at each such place. A migration has to produce the same numbers as the old pipeline before anyone can trust it; fixing behaviour is a separate, deliberate step.

## Considered Options

- **Infer the author's intent and emit corrected SQL.** Rejected: the output silently differs from the legacy system, and intent can only be guessed.
- **Match the dbt Jaffle Shop reference project.** Rejected: it drifts into hard-coding, and the enriched marts have no counterpart there. The reference is only a sanity check.

## Consequences

- Known case: in `EXP_CUSTOMER_ORDER_NUM` and `EXP_MARK_FIRST_CUSTOMER`, a "previous row" variable port is assigned before it is read. The order counter never resets per customer, and `UNIQUE_CUSTOMERS` is always 0.
- Mitigation happens after conversion: the warning names the transformation, explains the behaviour and suggests the corrected SQL, which a person applies as a reviewed change to the dbt project.
- Tests assert the literal behaviour, so applying a fix visibly changes a test expectation.
