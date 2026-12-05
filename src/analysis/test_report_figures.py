import hashlib
import unittest

from . import report_figures as rf

NAMES = ["schema", "distance", "small_world", "pagerank", "communities", "coverage", "runtime", "umap", "architecture"]


def digests():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(rf.OUT.glob("fig_*"))}


class ReportFiguresTest(unittest.TestCase):
    def test_complete_and_reproducible(self):
        rf.main()
        first = digests()
        for n in NAMES:
            for ext in ("pdf", "png"):
                self.assertGreater((rf.OUT / f"fig_{n}.{ext}").stat().st_size, 0)
        rf.main()
        self.assertEqual(digests(), first)


if __name__ == "__main__":
    unittest.main()
