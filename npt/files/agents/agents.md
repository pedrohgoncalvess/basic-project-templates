# AGENTS.md

## Working conventions

- Write commits in English using Conventional Commits (`type(scope): summary`). Use `type/short-description` for branches, with lowercase English words separated by hyphens.
- Keep code organized by responsibility. Prefer small, cohesive functions and follow the language and project conventions already in use.
- Keep unit tests fast and deterministic. Stub external services at their boundaries and test against real services only in explicitly enabled integration tests.
- Keep production credentials out of version control and sensitive data out of logs.
