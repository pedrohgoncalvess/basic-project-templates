## Platform agents module

- Keep agent definitions in `agents/agents.yaml` and keep referenced prompts and output schemas next to the catalog.
- Keep agent persistence changes in `database/migrations/agents/` and preserve the dependency on the OpenRouter migrations.
