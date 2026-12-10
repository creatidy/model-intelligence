"""Check support metadata in the locked development install."""

import unittest
from importlib.metadata import distribution
from importlib.resources import files

import model_intelligence


class BootstrapTests(unittest.TestCase):
    def test_development_install_exposes_package_metadata_and_typing_marker(self) -> None:
        metadata = distribution("model-intelligence").metadata
        self.assertEqual(metadata["Name"], "model-intelligence")
        self.assertEqual(metadata["Summary"], "Public AI ecosystem evidence, provenance and immutable publication")
        self.assertEqual(metadata["Requires-Python"], ">=3.12")
        self.assertEqual(metadata["License-Expression"], "Apache-2.0")
        self.assertEqual(metadata.get_all("Requires-Dist", []), [])
        self.assertTrue(files(model_intelligence).joinpath("py.typed").is_file())
