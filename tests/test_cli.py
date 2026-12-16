"""CLI naming regression check to avoid generic executable collisions."""
import tomllib
from pathlib import Path
import unittest

from academic_ai_evidence_auditor.cli import build_parser


ROOT = Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def test_parser_uses_the_unique_executable_name(self):
        self.assertEqual(build_parser().prog, "academic-evidence-auditor")

    def test_package_installs_only_the_unique_console_script(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["project"]["scripts"], {
            "academic-evidence-auditor": "academic_ai_evidence_auditor.cli:main"
        })


if __name__ == "__main__":
    unittest.main()
