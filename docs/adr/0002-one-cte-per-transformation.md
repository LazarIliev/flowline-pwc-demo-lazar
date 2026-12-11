# One CTE per transformation, via an intermediate representation

The converter parses the XML into a graph that knows nothing about SQL, then translates each transformation into one CTE named after it (a Router into one per output group; an Expression with stateful variable ports gets helper CTEs too, because SQL cannot nest window functions), and assembles every upstream CTE of a target into one query. We chose traceability over readable SQL: each CTE maps back to one box in PowerCenter, any step can be queried while debugging, and supporting a new transformation type means adding one translator.

## Considered Options

- **Merge steps into compact, hand-written-looking SQL.** Rejected: it needs optimiser-like logic, and every merge is a chance to change results.

## Consequences

- Generated models are verbose, with pass-through CTEs (for example, most sorters) and some models having dozens of steps.
- There is one model per target, and targets that share upstream steps each repeat those CTEs. A model uses `ref()` only where the mapping reads another target as a source; otherwise it uses `source()`.
