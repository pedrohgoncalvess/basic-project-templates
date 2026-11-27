"""Continuously synchronize OpenRouter model metadata and prices into PostgreSQL.

Dependencies: psycopg[binary]>=3.2
Environment: DATABASE_URL, optionally OPENROUTER_API_KEY and
OPENROUTER_SYNC_INTERVAL_SECONDS (defaults to 3600).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request
from collections.abc import Mapping

import psycopg
from psycopg.types.json import Jsonb

MODELS_URL = "https://openrouter.ai/api/v1/models"
PRICE_FIELDS = (
    "prompt",
    "completion",
    "request",
    "image",
    "web_search",
    "internal_reasoning",
    "input_cache_read",
    "input_cache_write",
)


def fetch_models(api_key: str | None = None) -> list[dict]:
    headers = {"Accept": "application/json", "User-Agent": "npt-openrouter-sync/1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(MODELS_URL, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    return payload["data"]


def _price(pricing: Mapping, name: str) -> str | None:
    value = pricing.get(name)
    return None if value in (None, "") else str(value)


def _upsert_model(cursor, model: Mapping) -> int:
    cursor.execute(
        """
        INSERT INTO "ai"."model" (
            provider_id, canonical_slug, name, description, context_length,
            architecture, top_provider, per_request_limits,
            supported_parameters, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (provider_id) DO UPDATE SET
            canonical_slug = EXCLUDED.canonical_slug,
            name = EXCLUDED.name,
            description = EXCLUDED.description,
            context_length = EXCLUDED.context_length,
            architecture = EXCLUDED.architecture,
            top_provider = EXCLUDED.top_provider,
            per_request_limits = EXCLUDED.per_request_limits,
            supported_parameters = EXCLUDED.supported_parameters,
            metadata = EXCLUDED.metadata,
            updated_at = now(),
            deleted_at = NULL
        RETURNING id
        """,
        (
            model["id"], model.get("canonical_slug"), model.get("name", model["id"]),
            model.get("description"), model.get("context_length"),
            Jsonb(model.get("architecture") or {}), Jsonb(model.get("top_provider") or {}),
            Jsonb(model.get("per_request_limits")) if model.get("per_request_limits") else None,
            model.get("supported_parameters") or [], Jsonb(dict(model)),
        ),
    )
    return cursor.fetchone()[0]


def _upsert_price(cursor, model_id: int, pricing: Mapping) -> None:
    values = tuple(_price(pricing, name) for name in PRICE_FIELDS)
    cursor.execute(
        """
        UPDATE "ai"."model_price"
        SET deleted_at = now()
        WHERE model_id = %s AND deleted_at IS NULL
          AND ROW(prompt, completion, request, image, web_search,
                  internal_reasoning, input_cache_read, input_cache_write)
              IS DISTINCT FROM ROW(%s::numeric, %s::numeric, %s::numeric, %s::numeric,
                                   %s::numeric, %s::numeric, %s::numeric, %s::numeric)
        """,
        (model_id, *values),
    )
    cursor.execute(
        """
        INSERT INTO "ai"."model_price" (
            model_id, prompt, completion, request, image, web_search,
            internal_reasoning, input_cache_read, input_cache_write
        )
        SELECT %s, %s, %s, %s, %s, %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1 FROM "ai"."model_price"
            WHERE model_id = %s AND deleted_at IS NULL
        )
        """,
        (model_id, *values, model_id),
    )


def sync_once(database_url: str, api_key: str | None = None) -> int:
    models = fetch_models(api_key)
    with psycopg.connect(database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                'SELECT provider_id FROM "ai"."model" WHERE deleted_at IS NULL'
            )
            registered_models = {row[0] for row in cursor.fetchall()}
            selected_models = [
                model for model in models if model["id"] in registered_models
            ]
            for model in selected_models:
                model_id = _upsert_model(cursor, model)
                _upsert_price(cursor, model_id, model.get("pricing") or {})
    return len(selected_models)


def run_forever() -> None:
    database_url = os.environ["DATABASE_URL"]
    api_key = os.getenv("OPENROUTER_API_KEY")
    interval = int(os.getenv("OPENROUTER_SYNC_INTERVAL_SECONDS", "3600"))
    while True:
        try:
            count = sync_once(database_url, api_key)
            print(f"OpenRouter catalog synchronized: {count} models")
        except Exception as error:
            print(f"OpenRouter synchronization failed: {error}")
        time.sleep(interval)


if __name__ == "__main__":
    run_forever()
