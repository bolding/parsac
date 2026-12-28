import unittest
import tempfile
from pathlib import Path

import parsac.job.gotm


class TestConfigVersion(unittest.TestCase):
    def _check(self, text: str) -> None:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "gotm.yaml"
            path.write_text(text)
            parsac.job.gotm.check_config_version(path)

    def test_current(self):
        self._check("version: 7\ntitle: test\n")
        self._check("version: 8\n")

    def test_old(self):
        with self.assertRaisesRegex(Exception, "has version 6.*gotm-py update"):
            self._check("version: 6\n")

    def test_missing(self):
        with self.assertRaisesRegex(Exception, "has no version"):
            self._check("title: test\n")

    def test_example(self):
        example = Path(__file__).parents[1] / "examples" / "nns_annual" / "gotm.yaml"
        parsac.job.gotm.check_config_version(example)


if __name__ == "__main__":
    unittest.main()
