# Generate DuckDB SQL only

The XML targets Oracle, but the generated models use DuckDB SQL so that every model can be run and checked locally; output that cannot be run cannot be verified. All function translation lives in one module, so another warehouse dialect means changing one place.

## Consequences

- Behaviour that differs between Oracle and DuckDB (notably Oracle treating `''` as NULL) must be documented as a source of wrong output.
