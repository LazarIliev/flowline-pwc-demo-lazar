# Agent conversation export

Tool: Claude Code (VS Code extension), model Claude Sonnet 5.5.

Start with the [main session](00-main-session.md): my messages, the design interview, and the orchestrating
agent starting and checking one subagent per milestone. Each subagent's own conversation, opening
with the prompt the orchestrating agent wrote for it:

| Subagent |
|---|
| [Milestone 0: setup](01-milestone-0-setup.md) |
| [Milestone 1: walking skeleton](02-milestone-1-skeleton.md) |
| [Fix: skip targets downstream of skipped ones](03-fix-skip-dependents.md) |
| [Milestone 2: expression parser](04-milestone-2-expressions.md) |
| [Milestone 3: main transformations](05-milestone-3-transformations.md) |
| [Milestone 4: Router and Union](06-milestone-4-router-union.md) |
| [Milestone 5: variable ports, warnings, report](07-milestone-5-variables-warnings.md) |
| [Milestone 6: end-to-end and reference tests](08-milestone-6-tests.md) |

## What is and is not in it

Converted from Claude Code's transcript files by a script that copies only selected things:

- **Included:** my typed messages, the agents' visible replies, subagent prompts and final reports,
  and each tool call with its input and result cut short (`[...]`).
- **Left out:** system prompts and injected context, tool and skill listings, skill file contents,
  the model's hidden thinking, web page contents, and anything outside the project folder.
- **Redacted:** email addresses, the home folder path (shown as `~`), temporary folder paths,
  session, agent and tool-call IDs, and the names of unrelated personal services.

The export is not complete to the end: it was made during milestone 7 (README and this export), so
it stops partway through the main session and does not include that last subagent's own
conversation. Its prompt is the last one in the main session.
