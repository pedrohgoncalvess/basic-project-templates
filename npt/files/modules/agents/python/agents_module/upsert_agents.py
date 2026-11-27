"""Read agents/agents.yaml and upsert its agents into PostgreSQL.

Dependencies: psycopg[binary]>=3.2 and PyYAML>=6.0
Environment: DATABASE_URL. Run with: python -m agents_module.upsert_agents
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
import yaml
from psycopg.types.json import Jsonb


def _safe_child(root: Path, relative_path: str) -> Path:
    target = (root / relative_path).resolve()
    if root != target and root not in target.parents:
        raise ValueError(f"Agent resource escapes the agents directory: {relative_path}")
    return target


def load_agents(catalog_path: str | Path = "agents/agents.yaml") -> list[dict]:
    catalog = Path(catalog_path).resolve()
    document = yaml.safe_load(catalog.read_text(encoding="utf-8"))
    if document.get("version") != 1 or not isinstance(document.get("agents"), dict):
        raise ValueError("agents.yaml must contain version: 1 and an agents mapping")

    agents: list[dict] = []
    for slug, metadata in document["agents"].items():
        prompt_path = _safe_child(catalog.parent, metadata["prompt"])
        schema_path = _safe_child(catalog.parent, metadata["structured_output_schema"])
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        json_schema = schema.get("json_schema", {})
        if schema.get("type") != "json_schema" or not {
            "name", "strict", "schema"
        }.issubset(json_schema):
            raise ValueError(f"{schema_path} is not an OpenRouter structured output schema")
        agents.append(
            {
                "slug": slug,
                "name": metadata["name"],
                "description": metadata["description"],
                "default_model": metadata["default_model"],
                "prompt": prompt_path.read_text(encoding="utf-8").strip(),
                "structured_output_schema": schema,
                "metadata": metadata.get("metadata") or {},
            }
        )
    return agents


def upsert_agents(database_url: str, agents: list[dict]) -> int:
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            for agent in agents:
                cursor.execute(
                    """
                    INSERT INTO "ai"."model" (provider_id, name, metadata)
                    VALUES (%s, %s, '{}'::jsonb)
                    ON CONFLICT (provider_id) DO UPDATE SET deleted_at = NULL
                    RETURNING id
                    """,
                    (agent["default_model"], agent["default_model"]),
                )
                model_id = cursor.fetchone()[0]
                cursor.execute(
                    """
                    INSERT INTO "ai"."agent" (
                        slug, name, description, default_model_id, prompt,
                        structured_output_schema, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (slug) DO UPDATE SET
                        name = EXCLUDED.name,
                        description = EXCLUDED.description,
                        default_model_id = EXCLUDED.default_model_id,
                        prompt = EXCLUDED.prompt,
                        structured_output_schema = EXCLUDED.structured_output_schema,
                        metadata = EXCLUDED.metadata,
                        updated_at = now(),
                        deleted_at = NULL
                    """,
                    (
                        agent["slug"], agent["name"], agent["description"], model_id,
                        agent["prompt"], Jsonb(agent["structured_output_schema"]),
                        Jsonb(agent["metadata"]),
                    ),
                )
    return len(agents)


if __name__ == "__main__":
    loaded = load_agents(os.getenv("AGENTS_CATALOG", "agents/agents.yaml"))
    count = upsert_agents(os.environ["DATABASE_URL"], loaded)
    print(f"Agents synchronized: {count}")
