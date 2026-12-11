# PowerCenter to dbt Conversion

Translating Informatica PowerCenter mappings into dbt models that compute the same data.

## Language

### PowerCenter

**Mapping**:
A graph describing how data flows from **Sources** through **Transformations** into **Targets**.
_Avoid_: Workflow, pipeline, job

**Source**:
A table definition that a **Mapping** reads from.

**Target**:
A table definition that a **Mapping** writes to.
_Avoid_: Sink, output table

**Transformation**:
One processing step in a **Mapping**, such as a filter, join or aggregation.
_Avoid_: Box, node, step

**Port**:
A named column on a **Transformation**, used for input, output or both.
_Avoid_: Field

**Variable Port**:
A **Port** internal to a **Transformation** that keeps its value from one row to the next.
_Avoid_: Local variable

**Connector**:
A link carrying one **Port**'s values into a **Port** of the next step.
_Avoid_: Edge, wire

**Master**:
The input of a joiner **Transformation** whose unmatched rows are dropped by a "Master Outer Join".
_Avoid_: Left side, main table

**Detail**:
The input of a joiner **Transformation** whose rows are all kept by a "Master Outer Join".
_Avoid_: Right side, child table

### Conversion

**Faithful Conversion**:
Output that computes what PowerCenter would compute, including behaviour the author probably did not intend.
_Avoid_: Correct conversion

**Conversion Warning**:
A notice that a **Faithful Conversion** looks unintended or may not behave exactly like PowerCenter.

**Unsupported Construct**:
Anything in a **Mapping** that cannot be converted faithfully, so no output is produced for the **Targets** that depend on it.

**Conversion Report**:
The list of every **Target** with its outcome, **Conversion Warnings** and **Unsupported Constructs**.

**Mitigation**:
A deliberate, human-reviewed change made after conversion to fix behaviour that a **Conversion Warning** flagged.
