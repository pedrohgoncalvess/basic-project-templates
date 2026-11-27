## OpenRouter module

- Keep catalog, price, and interaction schema changes in `database/migrations/openrouter/`. Preserve idempotent catalog synchronization.
- Configure synchronization with `DATABASE_URL` and load the optional `OPENROUTER_API_KEY` from the environment.
