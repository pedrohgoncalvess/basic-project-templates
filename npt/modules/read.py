from __future__ import annotations

import os
from collections.abc import Iterable

import yaml

from npt.utils import project_root


def _load_modules() -> dict:
    path = os.path.join(project_root, "modules", "main.yaml")
    with open(path, "r", encoding="utf-8") as file:
        return yaml.safe_load(file)["modules"]


def get_possible_modules() -> list[str]:
    return list(_load_modules().keys())


def get_modules_info() -> dict[str, str]:
    return {
        name: info.get("description", "No description available.")
        for name, info in _load_modules().items()
    }


def _split_selectors(selectors: Iterable[str] | None) -> list[str]:
    result: list[str] = []
    for selector in selectors or []:
        result.extend(part.strip() for part in selector.split(",") if part.strip())
    return result


def resolve_module_items(selectors: Iterable[str] | None) -> list[str]:
    """Return de-duplicated copy specifications for modules and their dependencies."""
    items, _ = resolve_module_selection(selectors)
    return items


def resolve_module_selection(
    selectors: Iterable[str] | None,
) -> tuple[list[str], list[str]]:
    """Return copy specifications and agent instruction fragments in dependency order.

    Selectors use ``module`` or ``module:variant``. A bare module uses the
    module's ``default_variant``. Dependencies inherit the selected variant.
    """
    modules = _load_modules()
    resolved: list[tuple[str, str]] = []
    resolving: set[tuple[str, str]] = set()

    def visit(name: str, variant: str | None = None) -> None:
        if name not in modules:
            choices = ", ".join(modules)
            raise ValueError(f"Module {name} does not exist. Existing modules: {choices}")

        definition = modules[name]
        selected_variant = variant or definition["default_variant"]
        key = (name, selected_variant)
        if key in resolved:
            return
        if key in resolving:
            raise ValueError(f"Cyclic module dependency detected at {name}")
        if selected_variant not in definition.get("variants", {}):
            choices = ", ".join(definition.get("variants", {}))
            raise ValueError(
                f"Variant {selected_variant} is not available for module {name}. "
                f"Available variants: {choices}"
            )

        resolving.add(key)
        for dependency in definition.get("depends_on", []):
            visit(dependency, selected_variant)
        resolving.remove(key)
        resolved.append(key)

    for selector in _split_selectors(selectors):
        name, separator, variant = selector.partition(":")
        visit(name, variant if separator else None)

    items: list[str] = []
    agent_instructions: list[str] = []
    for name, variant in resolved:
        definition = modules[name]
        for item in definition.get("shared", []) + definition["variants"][variant]:
            if item not in items:
                items.append(item)
        agent_instructions.extend(definition.get("agent_instructions", []))
    return items, list(dict.fromkeys(agent_instructions))
