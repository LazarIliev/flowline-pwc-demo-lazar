# Parse PowerCenter expressions with our own small parser

Expressions are tokenised, parsed into a tree and printed as SQL, with an explicit list of supported functions; anything else is reported as unsupported. The tree is also what lets the converter find column references and analyse variable ports.

## Considered Options

- **Regular-expression replacement.** Rejected: breaks on nesting and on commas inside strings, and lets unknown functions pass through into plausible but wrong SQL.
- **A SQL library such as `sqlglot`.** Rejected: it does not understand PowerCenter's expression language.
