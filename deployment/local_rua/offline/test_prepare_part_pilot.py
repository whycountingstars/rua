import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from deployment.local_rua.offline.prepare_part_pilot import audit, literal_assignment


class PartSourceTests(unittest.TestCase):
    def test_category_file_is_parsed_without_executing_code(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "categories.py"
            path.write_text("raise RuntimeError('must not execute')\nPACO_CATEGORIES = [1]\n")
            self.assertEqual(literal_assignment(path, "PACO_CATEGORIES"), [1])

    def test_changed_source_is_rejected_before_coverage_audit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = b"PACO_CATEGORIES = []\n"
            (root / "ontology_sources.json").write_text(
                json.dumps(
                    [{"file": "paco_categories.py", "sha256": hashlib.sha256(source).hexdigest()}]
                )
            )
            (root / "paco_categories.py").write_bytes(source + b"# changed\n")
            with self.assertRaisesRegex(ValueError, "Source digest mismatch"):
                audit(root, root / "unused.json")


if __name__ == "__main__":
    unittest.main()
