# Where the coding agent got something wrong

A log of real mistakes, added when they happen. Each entry says what the agent did, how it was caught and how it was fixed.

## 1. The input XML's line endings were rewritten on commit (milestone 0)

- **What happened:** the agent committed `FLOWLINE_DEMO_JAFFLESHOP.xml` without checking git's line-ending settings, so the committed copy had its Windows line endings (CRLF) converted and no longer matched the file as received.
- **How it was caught:** git printed `CRLF will be replaced by LF` during the first commit.
- **Fix:** added `.gitattributes` marking XML files as `-text` and re-added the file before moving on.
