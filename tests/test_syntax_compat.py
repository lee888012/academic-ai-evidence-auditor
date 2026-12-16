"""Ensure package syntax honors the declared Python 3.11 minimum."""
import ast
from pathlib import Path
import unittest


PACKAGE = Path(__file__).resolve().parents[1] / "src" / "academic_ai_evidence_auditor"


class SyntaxCompatibilityTests(unittest.TestCase):
    def test_all_package_modules_parse_as_python_311(self):
        for path in sorted(PACKAGE.glob("*.py")):
            with self.subTest(module=path.name):
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 11))


if __name__ == "__main__":
    unittest.main()
