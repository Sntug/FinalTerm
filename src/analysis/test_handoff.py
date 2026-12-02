import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from . import handoff as H
from .load import ROOT

SNAP = {"project_id": "p", "snapshot_id": "s:1", "content_hash": "abc", "path": "data/processed/mxh_cv_trend/graph"}


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        for path in H.TRACKED:
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, self.root / path)
        self.git("init", "-q")
        self.commit("code")
        self.write_outputs()

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                               "-C", str(self.root), *args], capture_output=True, text=True, check=True).stdout.strip()

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def put(self, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_bytes(text.encode("utf-8"))

    def write_outputs(self):
        self.put(f"{H.SNA_DIR}/summary.json", json.dumps({"snapshot": SNAP}))
        for folder, names in ((H.SNA_DIR, H.SNA_FILES[:-1]), (H.EMBED_DIR, H.EMBED_FILES)):
            for name in names:
                self.put(f"{folder}/{name}", "a,b\n1,2\n3,4\n")
        self.put(H.RECEIPT, json.dumps({"locked": True, "project_id": "p", "snapshot_id": "s:1", "content_sha256": "abc",
                                        "snapshot_dir": SNAP["path"]}))
        self.runtime()

    def runtime(self):
        part = lambda folder, names, code, config: {
            "files": {n: H.sha((self.root / folder / n).read_bytes()) for n in names},
            "code": {p: H.sha((self.root / p).read_bytes()) for p in code},
            "config": {"path": config, "sha256": H.sha((self.root / config).read_bytes())},
            "steps": {"x": {"seconds": 1.0, "calls": 1}}, "total_s": 1.0}
        report = {"environment": {**{k: SNAP[k] for k in ("project_id", "snapshot_id", "content_hash")}, "python": "3.12.0",
                                  "libraries": {"numpy": "1"}, "cpu": "cpu", "ram_bytes": 1, "measured_at": "t"},
                  "sna": part(H.SNA_DIR, H.SNA_FILES, H.SNA_CODE, H.SNA_CONFIG),
                  "embed": part(H.EMBED_DIR, H.EMBED_FILES, H.EMBED_CODE, H.EMBED_CONFIG)}
        self.put(H.RUNTIME, json.dumps(report))

    def manifests(self):
        return [(self.root / d / "manifest.json") for d in (H.SNA_DIR, H.EMBED_DIR)]

    def fails(self, text=""):
        with self.assertRaises(SystemExit) as cm:
            H.run(self.root)
        self.assertTrue(str(cm.exception).startswith("LỖI: "))
        self.assertIn(text, str(cm.exception))
        self.assertFalse(any(m.exists() for m in self.manifests()))

    def test_success_is_reproducible_after_results_commit(self):
        paths, commit = H.run(self.root)
        self.assertEqual(commit, self.git("rev-parse", "HEAD"))
        first = [p.read_bytes() for p in paths]
        sna = json.loads(first[0])
        self.assertEqual((sna["version"], sna["code_commit"], sna["seed"]["louvain"]), ("h9-b-1.0.0", commit, 42))
        entry = next(f for f in sna["files"] if f["path"] == "communities.csv")
        self.assertEqual((entry["record_count"], entry["sha256"]),
                         (2, H.sha((self.root / H.SNA_DIR / "communities.csv").read_bytes())))
        self.assertEqual(json.loads(first[1])["version"], "h12-b-1.0.0")
        self.commit("results")
        self.assertEqual([p.read_bytes() for p in H.run(self.root)[0]], first)

    def test_uncommitted_code_change_fails(self):
        self.put("src/analysis/sna.py", "x = 1\n")
        self.fails("src/analysis/sna.py")

    def test_snapshot_mismatch_fails(self):
        self.put(H.RECEIPT, json.dumps({"locked": True, "project_id": "p", "snapshot_id": "other", "content_sha256": "abc",
                                        "snapshot_dir": SNAP["path"]}))
        self.fails("snapshot_id")

    def test_unlocked_receipt_fails(self):
        self.put(H.RECEIPT, json.dumps({"locked": False, "project_id": "p", "snapshot_id": "s:1", "content_sha256": "abc",
                                        "snapshot_dir": SNAP["path"]}))
        self.fails("locked")

    def test_tampered_output_fails(self):
        self.put(f"{H.SNA_DIR}/communities.csv", "a,b\n9,9\n")
        self.fails("communities.csv")

    def test_recorded_code_hash_mismatch_fails(self):
        report = json.loads((self.root / H.RUNTIME).read_text(encoding="utf-8"))
        report["embed"]["code"][H.EMBED_CODE[0]] = "0" * 64
        self.put(H.RUNTIME, json.dumps(report))
        self.fails("src.analysis.runtime")


if __name__ == "__main__":
    unittest.main()
