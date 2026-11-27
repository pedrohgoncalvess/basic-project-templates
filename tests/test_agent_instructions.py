from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml

from npt.main import main


class AgentInstructionsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def generate(self, name, *args):
        argv = ["npt", "--name", name, "--path", str(self.root), *args]
        with patch("sys.argv", argv), patch("npt.main.pyperclip.copy"):
            main()
        project = self.root / name
        instructions = project / "AGENTS.md"
        self.assertIn("AGENTS.md", {path.name for path in project.iterdir()})
        self.assertFalse((project / "agents" / "agents.md").exists())
        return instructions.read_text(encoding="utf-8")

    def test_local_templates_include_only_applicable_rules(self):
        for template, expected in {
            "default": set(),
            "ml": {"Machine learning"},
            "etl-airflow": {"Apache Airflow", "PostgreSQL", "Docker"},
        }.items():
            with self.subTest(template=template):
                content = self.generate(template, "--template", template)
                headings = [line[3:] for line in content.splitlines() if line.startswith("## ")]
                self.assertEqual(set(headings), expected | {"Working conventions"})

    def test_modules_share_instructions_across_dependencies_and_variants(self):
        content = self.generate(
            "pipeline",
            "--template", "etl-airflow",
            "--modules", "openrouter:python,agents:python", "agents:scala",
        )
        for heading in ("PostgreSQL", "OpenRouter module", "Platform agents module"):
            self.assertEqual(content.count(f"## {heading}\n"), 1)
        self.assertLess(content.index("## OpenRouter module"), content.index("## Platform agents module"))
        self.assertNotIn("## FastAPI", content)

    def test_custom_files_with_removals_and_modules_get_instructions(self):
        config = self.root / "custom.yaml"
        config.write_text(yaml.safe_dump({"projects": [{
            "name": "custom",
            "path": str(self.root),
            "modules": ["openrouter"],
            "files": {"add": ["database"], "remove": ["database/migrations/20241210_01_LQSl5.sql"]},
        }]}), encoding="utf-8")
        content = self.generate("custom", "--custom", str(config))
        self.assertIn("## Working conventions", content)
        self.assertIn("## OpenRouter module", content)
        self.assertNotIn("## Platform agents module", content)

    def test_remote_templates_keep_existing_root_instructions(self):
        def download(_owner, _repo, destination, _branch):
            project = Path(destination)
            project.mkdir()
            (project / "agents.md").write_text("## Upstream conventions\n", encoding="utf-8")

        with patch("npt.main.download_gh_repo", side_effect=download):
            api = self.generate("service", "--template", "api")
            prefect = self.generate("flow", "--template", "etl-prefect")
        self.assertIn("## FastAPI", api)
        self.assertIn("## PostgreSQL", api)
        self.assertIn("## Upstream conventions", api)
        self.assertIn("## Prefect", prefect)
        self.assertIn("## Upstream conventions", prefect)
        self.assertNotIn("## FastAPI", prefect)
