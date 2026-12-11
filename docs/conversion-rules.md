# Conversion rules

| Transformation | SQL |
|---|---|
| Source Qualifier | `select` from `ref()` or `source()`; Source Filter becomes `where`, Select Distinct becomes `distinct` |
| Expression | `select <expressions>`; variable ports per [ADR 0005](adr/0005-variable-ports-as-window-functions.md) |
| Filter | `where <condition>` |
| Joiner, Normal | `inner join` |
| Joiner, Master Outer | detail `left join` master (all detail rows are kept) |
| Joiner, Detail Outer / Full Outer | detail `right join` / `full join` master (not used by the sample) |
| Aggregator | `group by` the group-by ports |
| Sorter | pass-through (`distinct` if set); sort keys are carried forward for window functions |
| Router | one CTE per output group with its own `where`; the default group takes rows matching no group |
| Union (a Custom Transformation) | `union all`, columns matched by position within each input group |
| Target | the model's final `select`, materialised as a table (the mappings truncate before each load) |

## Reported as unsupported

The target is skipped, with the reason, when it needs any of these:

- A setting on a transformation that could change the output and is not translated, including any setting the converter does not know.
- A default value on an input port (it replaces NULLs or drops rows).
- A stateful variable port: one that reads itself or a variable defined below it (until ADR 0005 is implemented).
- An Aggregator without group-by ports, or an output that reads a column which is neither grouped by nor aggregated.
- A Sorter with Distinct that ignores letter case.
- A join condition other than `master port = detail port`, optionally several joined by `AND`.

## Join warning

A Master Outer Join keeps the **Detail** rows, despite its name. Warn when later logic handles NULLs in columns from the detail side, where they can never come from the join: the author probably expected the other side to be kept. Known case: `JNR_CUSTOMERS_ORDERS` drops customers who have no orders.

Mitigation: swap which input is master, or change the join in the generated SQL as a reviewed change.
