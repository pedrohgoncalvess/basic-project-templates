## FastAPI

- Group routes, request and response contracts, services, and repositories by domain. Keep HTTP handling in routes, business logic in services, and SQL in repositories.
- Translate domain errors in a central exception handler. Keep the `detail`, `code`, and `correlation_id` response fields consistent. Preserve required headers and keep internal error details out of responses.
- Include the correlation ID in structured request logs. Use public UUIDs in external API contracts and keep internal primary keys for database relationships.
- Exercise endpoint contracts with infrastructure dependencies overridden at the application entry point.
