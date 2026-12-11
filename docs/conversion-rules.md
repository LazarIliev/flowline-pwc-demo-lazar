# Conversion rules

| Transformation | SQL |
|---|---|
| Source Qualifier | `select` from `ref()` or `source()`; Source Filter becomes `where`, Select Distinct becomes `distinct` |
| Expression | `select <expressions>`; variable ports per [ADR 0005](adr/0005-variable-ports-as-window-functions.md) |
| Filter | `where <condition>` |
| Joiner, Normal | `inner join` |
| Joiner, Master Outer | detail `left join` master (all detail rows are kept) |
| Aggregator | `group by` the group-by ports |
| Sorter | pass-through (`distinct` if set); sort keys are carried forward for window functions |
| Router | one CTE per output group with its own `where`; the default group takes rows matching no group |
| Union (a Custom Transformation) | `union all`, columns matched by position within each input group |
| Target | the model's final `select`, materialised as a table (the mappings truncate before each load) |

## Join warning

A Master Outer Join keeps the **Detail** rows, despite its name. Warn when later logic handles NULLs in columns from the detail side, where they can never come from the join: the author probably expected the other side to be kept. Known case: `JNR_CUSTOMERS_ORDERS` drops customers who have no orders.

Mitigation: swap which input is master, or change the join in the generated SQL as a reviewed change.
