import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from model_intelligence.catalog_delta import BEFORE, CORRECTION, LAUNCH, MODEL, PROVIDER, compare


class CatalogComparison(TestCase):
    def test_only_complete_verified_pairs_establish_a_delta(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            pins: dict[str, dict[str, str | None]] = {}

            def put(pin: str, path: str, text: str) -> None:
                file = root / pin / path
                file.parent.mkdir(parents=True, exist_ok=True)
                _ = file.write_bytes(text.encode())
                pins.setdefault(pin, {})[path] = hashlib.sha256(text.encode()).hexdigest()

            for pin, threshold in ((LAUNCH, 200), (CORRECTION, 300)):
                put(pin, MODEL, f"# {pin}\nschema=2\n[capabilities]\n[limit]\ncontext=500\n[modalities]")
                put(pin, PROVIDER, f"schema=2\n[capabilities]\n[api]\n[cost]\nwhen={{context={{gt={threshold}}}}}")
            with patch.dict("model_intelligence.catalog_delta._PINS", pins):
                self.assertEqual(compare(root, BEFORE, LAUNCH)["added"], [MODEL, PROVIDER])
                self.assertEqual(compare(root, LAUNCH, BEFORE)["removed"], [MODEL, PROVIDER])
                report = compare(root, LAUNCH, CORRECTION)
                self.assertEqual(report, compare(root, LAUNCH, CORRECTION))
                self.assertEqual(
                    report["changed"],
                    [
                        {
                            "path": PROVIDER,
                            "category": "pricing",
                            "field": "cost",
                            "before": {"when": {"context": {"gt": 200}}},
                            "after": {"when": {"context": {"gt": 300}}},
                        }
                    ],
                )
                file = root / CORRECTION / PROVIDER
                file.unlink()
                with self.assertRaises(FileNotFoundError):
                    compare(root, LAUNCH, CORRECTION)
                _ = file.write_bytes(b"schema=2")
                with self.assertRaisesRegex(ValueError, "digest"):
                    compare(root, LAUNCH, CORRECTION)
                put(CORRECTION, PROVIDER, "schema=2")
                with self.assertRaisesRegex(ValueError, "schema"):
                    compare(root, LAUNCH, CORRECTION)
