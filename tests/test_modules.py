import unittest

from npt.modules import get_possible_modules, resolve_module_items


class ModuleCatalogTest(unittest.TestCase):
    def test_catalog_contains_composable_modules(self):
        self.assertEqual(get_possible_modules(), ["openrouter", "agents"])

    def test_agents_includes_openrouter_in_dependency_order(self):
        items = resolve_module_items(["agents:python"])
        self.assertIn(
            "modules/openrouter/python/openrouter_module >> openrouter_module", items
        )
        self.assertIn("modules/agents/python/agents_module >> agents_module", items)
        self.assertLess(
            items.index("modules/openrouter/python/openrouter_module >> openrouter_module"),
            items.index("modules/agents/python/agents_module >> agents_module"),
        )

    def test_scala_variant_propagates_to_dependencies(self):
        items = resolve_module_items(["agents:scala"])
        self.assertTrue(any("modules/openrouter/scala" in item for item in items))
        self.assertTrue(any("modules/agents/scala" in item for item in items))
        self.assertFalse(any("/python/" in item for item in items))

    def test_comma_separated_selectors_are_supported_and_deduplicated(self):
        items = resolve_module_items(["openrouter:python,agents:python"])
        self.assertEqual(len(items), len(set(items)))

    def test_unknown_module_has_a_clear_error(self):
        with self.assertRaisesRegex(ValueError, "does not exist"):
            resolve_module_items(["unknown"])


if __name__ == "__main__":
    unittest.main()
