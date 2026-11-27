## PostgreSQL

- Read database configuration from the environment and reuse the existing connection or session entry point. Keep commit and rollback at the unit-of-work boundary.
- Use versioned schema migrations with rollback steps. Keep database objects in explicit domain schemas and quote schema and table names.
- Use snake_case and explicit constraint and index names. Follow the existing suffix conventions for new columns, including `_dt` for dates, `_at` for timestamps with time zone, `_vl` for amounts, and `_qt` for quantities.
