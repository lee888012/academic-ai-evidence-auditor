"""When Python 3.9 is installed, check direct source imports without changing it."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
PACKAGE_PATH = ROOT / "src"
INTERPRETER = shutil.which("python3.9") or shutil.which("python3")


class Python39ImportTests(unittest.TestCase):
    def test_source_imports_on_python_39_when_available(self):
        if not INTERPRETER:
            self.skipTest("no Python interpreter available for the compatibility smoke check")
        version_result = subprocess.run(
            [INTERPRETER, "--version"], capture_output=True, text=True, check=True
        )
        version = version_result.stdout + version_result.stderr
        if "Python 3.9." not in version:
            self.skipTest("Python 3.9 is not installed on this runner")
        environment = dict(os.environ)
        environment["PYTHONPATH"] = str(PACKAGE_PATH)
        subprocess.run(
            [
                INTERPRETER,
                "-B",
                "-c",
                "import academic_ai_evidence_auditor.audit, "
                "academic_ai_evidence_auditor.cli, "
                "academic_ai_evidence_auditor.reports",
            ],
            cwd=str(ROOT),
            env=environment,
            check=True,
        )


if __name__ == "__main__":
    unittest.main()
