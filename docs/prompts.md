# Prompts given to the coding agent

Tool: Claude Code (VS Code extension), model Claude Sonnet 5.5.

## 1. Initial prompt (design session)

```
/mattpocock-skills:grill-with-docs I have a take-home interview exercise for a Product Engineer role: build a converter from Informatica PowerCenter XML to dbt models. Read @ASSIGNMENT.md for the full brief; it is the source of truth.

Summary:
- Input: @FLOWLINE_DEMO_JAFFLESHOP.xml, a PowerCenter export of the Jaffle Shop project with 3 mappings (staging, core marts, enriched marts). It uses Source Qualifier, Expression, Joiner, Aggregator, Sorter, Router, Filter and Custom (Union) transformations.
- Output: equivalent dbt models, derived from the XML by generic conversion logic. Hard-coding the Jaffle Shop SQL is not allowed.
- Verification: tests are required, and the output can be checked against https://github.com/dbt-labs/jaffle_shop_duckdb (runs locally with DuckDB).
- Time budget: about 4 hours, due within one week. Reasoning matters more than full coverage.
- Deliverable: a repo with a README covering how to run it, assumptions and what is not handled, where the output is most likely wrong, where the coding agent got something wrong and how I caught it, the prompts I gave (starting with the initial one), and a short outline of my process. Include the exported conversation if possible.
- I must understand and be able to explain every part of the code.

My starting point: I am not expected to know PowerCenter or dbt in advance, so explain concepts briefly as they come up.

What I want from this session:
1. Grill me on the key decisions, one question at a time, with your recommended answer for each: language, parser and intermediate representation design, how each transformation type maps to SQL, model granularity (one model per target, with ref() between them), target SQL dialect (the XML targets Oracle, verification runs on DuckDB), handling of unsupported constructs, and testing strategy.
2. Record the decisions and domain terms in docs (glossary and ADRs) that I can reuse in the README.
3. End with a step-by-step implementation plan that fits the 4-hour budget, with milestones, what to cut if time runs short, and how to verify each step.

Don't write any code until I approve the plan.
```

## 2. Answers to the design questions

| Question | Reply |
|---|---|
| Follow the XML, the author's intent, or the reference project? | "yes, follow the XML, add warnings and have in mind in the plan how after the convertion this could be potentially be mitigated." |
| Language | "yes, use Python" |
| Structure | "yes, go with this structure" |
| Model granularity | "yes, one model per target with ref() and source()" |
| SQL dialect | "yes, target DuckDB only" |
| Expression translation | "yes, write our own small expression parser" |
| Variable ports | "yes, handle variable ports with these rules" |
| Transformation mappings | "yes, use these mappings and add the join warning" |
| Unsupported constructs | "yes, skip and report" |
| Testing | "yes, test in these three layers" |

## 3. Plan approval

"yes, approve but I would like to spin up a separete agent to do the steps one by one."

## 4. Implementation, one agent per milestone

The orchestrating agent wrote each subagent's prompt from these replies; those prompts are in the [conversation export](conversation/README.md).

| Step | Reply |
|---|---|
| After milestone 0 | "yes, start milestone 1 with new agent" |
| After milestone 1 (the generated project did not run because of a `ref()` to a skipped model) | "yes, make the skip fix with new agent and after that start milestone 2 with new agent" |
| After milestone 2 | "yes, start milestone 3, including that fix with new agent" (the fix: default database filename did not match the data script) |
| After milestone 3 (columns wired into targets under each other's names were found) | "yes" to: start a new agent for milestone 4, and add a crossed-wiring warning to milestone 5 |
| After milestone 4 | "yes, start milestone 5 with new agent" |
| After milestone 5 | "shall I take some new actions in particular to the @output/conversion_report.md ?" |
| Same | "yes, start milestone 6 with new agent" |
| After milestone 6 | "yes, start milestone 7 with new agent" |
| After milestone 7 (a reusable transformation crashed the converter) | "yes, fix the reusable transformation crash with new agent" |
