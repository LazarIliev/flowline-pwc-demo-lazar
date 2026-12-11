# Conversion rules

| Transformation | SQL |
|---|---|
| Source Qualifier | `select` from `ref()` or `source()`; Select Distinct becomes `distinct` (a Source Filter is unsupported) |
| Expression | `select <expressions>`; variable ports per [ADR 0005](adr/0005-variable-ports-as-window-functions.md) |
| Filter | `where <condition>` |
| Joiner, Normal | `inner join` |
| Joiner, Master Outer | detail `left join` master (all detail rows are kept) |
| Joiner, Detail Outer / Full Outer | detail `right join` / `full join` master (not used by the sample) |
| Aggregator | `group by` the group-by ports |
| Sorter | pass-through (`distinct` if set); sort keys are carried forward for window functions |
| Router | one CTE per output group that is read, named `<router>__<group>`, with its own `where`; a row can be in several groups; the default group takes rows matching no group, including rows where a condition is NULL |
| Union (a Custom Transformation) | `union all`; the XML's `FIELDDEPENDENCY` elements say which input port fills which output column (in the sample this is the same as matching by position within the group); an unconnected input port gives NULL, and a group with nothing connected gives no rows |
| Target | the model's final `select`, materialised as a table (the mappings truncate before each load) |

## Reported as unsupported

The target is skipped, with the reason, when it needs any of these:

- A reusable transformation (defined in the folder, not in the mapping) or a mapplet.
- A source or target definition that is not in the export (a shortcut looks like this), or a reference to an instance that the mapping does not have.
- A setting on a transformation that could change the output and is not translated, including any setting the converter does not know. A Source Qualifier is the exception: only its SQL override, Source Filter and User Defined Join are checked, and any of them skips the target.
- A default value on an input port (it replaces NULLs or drops rows).
- A stateful variable port other than the two shapes under [Variable ports](#variable-ports), or one where the row order is unknown.
- An Aggregator without group-by ports, or an output that reads a column which is neither grouped by nor aggregated.
- A Sorter with Distinct that ignores letter case.
- A Custom Transformation other than a Union, or a Union where an input group does not have exactly one input port for each output column.
- A join condition other than `master port = detail port`, optionally several joined by `AND`.

## Variable ports

| A variable port reads | SQL |
|---|---|
| a variable above it | that variable's formula, copied in |
| a variable below it that is a plain copy of an input | `lag()` of that input; on the first row `0`, `''` or `0001-01-01` by type |
| itself, as `IIF(condition, v + 1, 1)` | a counter: a running `sum()` marks where the condition is false or NULL, and `row_number()` counts within each run |

The initial values follow the PowerCenter Transformation Guide ("Variable Initialization", read through a search summary because the page refused automated requests): variables start at zero, empty string or 01/01/0001, never NULL. A counter's first row is therefore 1 either way.

The last two need the rows in order. The converter follows the connectors back to a Sorter, through Expressions, Filters and Routers (which may rename the keys). A Union, Joiner, Aggregator or no Sorter at all means no known order. The Sorter's direction, "Null Treated Low" and "Case Sensitive" settings are applied. The Expression then becomes up to four CTEs: `__ordered`, `__previous_row`, `__restarts` and its own.

## Warnings

A warning changes no SQL. It applies to every model with the flagged step upstream, including models that read an affected one through `ref()`. It appears in `conversion_report.md` and as a comment at the top of the model.

| Warning | Fires when |
|---|---|
| Variable port order | a comparison's two sides are the same value once the variables assigned so far are filled in, such as `v_PREV_ID = ID` after `v_PREV_ID` was set to `ID` |
| Join direction | see below |
| Crossed connectors | a column is wired into a differently named input although the destination has an input with its name, which gets nothing of that name. A number suffix (`ID` to `ID1`) is ignored |
| Pre / post SQL | there is any, other than a pre-SQL that only truncates the target's own table |

## Join warning

A Master Outer Join keeps the **Detail** rows, despite its name. Warn when later logic calls `ISNULL` on columns from the detail side, where NULLs can never come from the join: the author probably expected the other side to be kept. The column is followed downstream for as long as it is passed on unchanged. Known cases: `JNR_CUSTOMERS_ORDERS` drops customers who have no orders, and `JNR_ORDERS_ITEMS_AGG` drops the 483 orders that have no items.

In the sample it fires on 9 joiners and stays quiet on the tenth Master Outer Join, `JNR_ADD_LOCATION_INFO`, whose NULL filter is on a master column.

Mitigation: swap which input is master, or change the join in the generated SQL as a reviewed change.
