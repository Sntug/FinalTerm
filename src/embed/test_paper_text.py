import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from .paper_text import CONFIG, load_config, main, run_discovery


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return path


def _make_fixture(tmp: Path, n_papers: int = 8):
    papers = []
    texts_rows = []
    for i in range(n_papers):
        pid = f"cvf:ICCV2025:Paper_{i:02d}"
        theme = "diffusion image synthesis latent denoising" if i < n_papers // 2 else "point cloud 3d detection lidar"
        title = f"Method {i}: {theme} — naïve café"
        abstract = f"We study {theme} with benchmark evaluation {i}."
        papers.append(pid)
        for field, text in (("title", title), ("abstract", abstract)):
            texts_rows.append(
                {
                    "paper_id": pid,
                    "field_name": field,
                    "normalized_text": text,
                    "text_version_id": f"tv:{pid}:{field}:v1",
                    "normalized_text_sha256": _sha256_bytes(text.encode("utf-8")),
                }
            )

    texts_path = tmp / "texts.jsonl"
    texts_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in texts_rows) + "\n",
        encoding="utf-8",
    )
    allowed_path = _write_csv(
        tmp / "allowed_discovery_ids.csv",
        ["paper_id"],
        [{"paper_id": p} for p in papers[:6]],
    )
    holdout_path = _write_csv(
        tmp / "holdout_ids.csv",
        ["paper_id"],
        [{"paper_id": papers[6]}],
    )
    exclusions_path = _write_csv(
        tmp / "exposure_exclusions.csv",
        ["paper_id", "reason"],
        [{"paper_id": papers[7], "reason": "historical_audit"}],
    )
    gold_path = _write_csv(
        tmp / "gold_set.csv",
        ["paper_id", "split"],
        [{"paper_id": "cvf:CVPR2024:Legacy_Gold_01", "split": "test"}],
    )
    return papers, texts_path, allowed_path, holdout_path, exclusions_path, gold_path


class PaperTextDiscoveryTests(unittest.TestCase):
    def test_config_forbids_fastrp_and_umap_claims(self):
        cfg = load_config(CONFIG)
        self.assertEqual(cfg["seed"], 20261210)
        self.assertTrue(cfg["guards"]["forbid_fastrp"])
        self.assertTrue(cfg["guards"]["forbid_umap_trend_claims"])
        self.assertTrue(cfg["guards"]["require_allowlist"])

    def test_rejects_holdout_leakage_before_vectorizing(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            papers, texts_path, _, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)
            bad_allowed = _write_csv(
                tmp / "bad_allowed.csv",
                ["paper_id"],
                [{"paper_id": papers[0]}, {"paper_id": papers[6]}],
            )
            with self.assertRaisesRegex(ValueError, "holdout"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=bad_allowed,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=tmp / "out",
                )
            self.assertFalse((tmp / "out" / "clusters.csv").exists())

    def test_rejects_historical_gold_and_exclusions_in_allowlist(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            papers, texts_path, _, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)

            bad_exc = _write_csv(
                tmp / "bad_exc.csv",
                ["paper_id"],
                [{"paper_id": papers[0]}, {"paper_id": papers[7]}],
            )
            with self.assertRaisesRegex(ValueError, "exclusion"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=bad_exc,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=tmp / "out1",
                )

            bad_gold = _write_csv(
                tmp / "bad_gold.csv",
                ["paper_id"],
                [{"paper_id": papers[0]}, {"paper_id": "cvf:CVPR2024:Legacy_Gold_01"}],
            )
            with self.assertRaisesRegex(ValueError, "gold"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=bad_gold,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=tmp / "out2",
                )

    def test_rejects_empty_duplicate_allowlist_and_text_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            papers, texts_path, allowed_path, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)

            empty_allowed = _write_csv(tmp / "empty.csv", ["paper_id"], [])
            with self.assertRaisesRegex(ValueError, "empty"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=empty_allowed,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=tmp / "out_empty",
                )

            dup_allowed = _write_csv(
                tmp / "dup.csv",
                ["paper_id"],
                [{"paper_id": papers[0]}, {"paper_id": papers[0]}],
            )
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=dup_allowed,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=tmp / "out_dup",
                )

            tampered_rows = [json.loads(line) for line in texts_path.read_text(encoding="utf-8").splitlines() if line]
            tampered_rows[0]["normalized_text"] = "tampered text"
            tampered_path = tmp / "tampered.jsonl"
            tampered_path.write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in tampered_rows) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=allowed_path,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=tampered_path,
                    output_dir=tmp / "out_bad_hash",
                )

    def test_deterministic_replay_and_manifest_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _, texts_path, allowed_path, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)
            out1 = tmp / "run1"
            out2 = tmp / "run2"

            for out in (out1, out2):
                run_discovery(
                    config_path=CONFIG,
                    allowed_ids_path=allowed_path,
                    holdout_ids_path=holdout_path,
                    exclusions_path=exclusions_path,
                    historical_gold_path=gold_path,
                    texts_jsonl_path=texts_path,
                    output_dir=out,
                )

            for fname in ("clusters.csv", "neighbors.csv", "manifest.json"):
                self.assertEqual(
                    (out1 / fname).read_bytes(),
                    (out2 / fname).read_bytes(),
                    f"Determinism mismatch on {fname}",
                )

            manifest = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["seed"], 20261210)
            self.assertFalse(manifest["fastrp_used"])
            self.assertFalse(manifest["umap_used"])
            self.assertTrue(manifest["holdout_excluded_verified"])
            self.assertEqual(manifest["allowed_paper_count"], 6)
            for key in ("config_sha256", "allowed_ids_sha256"):
                self.assertRegex(manifest[key], r"^[0-9a-f]{64}$")
            for guard_hash_key in ("holdout_ids_sha256", "exclusions_sha256", "historical_gold_sha256"):
                self.assertRegex(manifest["guards"][guard_hash_key], r"^[0-9a-f]{64}$")
            for lib in ("python", "numpy", "scipy", "scikit_learn"):
                self.assertIn(lib, manifest["runtime"])
            self.assertEqual(
                manifest["files"]["clusters.csv"]["sha256"],
                _sha256_bytes((out1 / "clusters.csv").read_bytes()),
            )
            self.assertEqual(
                manifest["files"]["neighbors.csv"]["sha256"],
                _sha256_bytes((out1 / "neighbors.csv").read_bytes()),
            )

    def test_rejects_missing_or_empty_guard_files(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _, texts_path, allowed_path, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)
            empty_holdout = _write_csv(tmp / "empty_holdout.csv", ["paper_id"], [])
            empty_exc = _write_csv(tmp / "empty_exc.csv", ["paper_id", "reason"], [])
            empty_gold = _write_csv(tmp / "empty_gold.csv", ["paper_id", "split"], [])

            cases = [
                ("holdout", dict(holdout_ids_path=None, exclusions_path=exclusions_path, historical_gold_path=gold_path)),
                ("exclusion", dict(holdout_ids_path=holdout_path, exclusions_path=None, historical_gold_path=gold_path)),
                ("holdout", dict(holdout_ids_path=tmp / "missing_holdout.csv", exclusions_path=exclusions_path, historical_gold_path=gold_path)),
                ("gold", dict(holdout_ids_path=holdout_path, exclusions_path=exclusions_path, historical_gold_path=tmp / "missing_gold.csv")),
                ("holdout", dict(holdout_ids_path=empty_holdout, exclusions_path=exclusions_path, historical_gold_path=gold_path)),
                ("exclusion", dict(holdout_ids_path=holdout_path, exclusions_path=empty_exc, historical_gold_path=gold_path)),
                ("gold", dict(holdout_ids_path=holdout_path, exclusions_path=exclusions_path, historical_gold_path=empty_gold)),
            ]
            for idx, (pattern, kwargs) in enumerate(cases):
                out = tmp / f"guard_fail_{idx}"
                with self.assertRaisesRegex(ValueError, pattern):
                    run_discovery(
                        config_path=CONFIG,
                        allowed_ids_path=allowed_path,
                        texts_jsonl_path=texts_path,
                        output_dir=out,
                        **kwargs,
                    )
                self.assertFalse(out.exists())

    def test_cli_requires_holdout_and_exclusions_args(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            _, texts_path, allowed_path, holdout_path, exclusions_path, gold_path = _make_fixture(tmp)
            missing_holdout_argv = [
                "paper_text",
                "--allowed-ids", str(allowed_path),
                "--exclusions", str(exclusions_path),
                "--historical-gold", str(gold_path),
                "--texts-jsonl", str(texts_path),
                "--output-dir", str(tmp / "cli_out1"),
            ]
            with mock.patch("sys.argv", missing_holdout_argv):
                with self.assertRaises(SystemExit) as ctx:
                    main()
                self.assertNotEqual(ctx.exception.code, 0)

            missing_exc_argv = [
                "paper_text",
                "--allowed-ids", str(allowed_path),
                "--holdout-ids", str(holdout_path),
                "--historical-gold", str(gold_path),
                "--texts-jsonl", str(texts_path),
                "--output-dir", str(tmp / "cli_out2"),
            ]
            with mock.patch("sys.argv", missing_exc_argv):
                with self.assertRaises(SystemExit) as ctx:
                    main()
                self.assertNotEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
