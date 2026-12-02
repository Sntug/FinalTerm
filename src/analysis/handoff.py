import csv
import hashlib
import json
import subprocess
from pathlib import Path

from .load import ROOT
from .runtime import EMBED_CODE, EMBED_CONFIG, SNA_CODE, SNA_CONFIG

SELF = "src/analysis/handoff.py"
TRACKED = tuple(dict.fromkeys((*SNA_CODE, *EMBED_CODE, SNA_CONFIG, EMBED_CONFIG, SELF)))
SNA_DIR, EMBED_DIR = "outputs/trend/sna", "outputs/trend/embed"
SNA_FILES = ("communities.csv", "group_ranking.csv", "kcore.csv", "pagerank_author.csv", "pagerank_institution.csv", "summary.json")
EMBED_FILES = ("similar_topics.csv", "topic_umap.csv")
RUNTIME = f"{SNA_DIR}/runtime_h8.json"
RECEIPT = "outputs/trend/snapshot_check.json"
HASHING = ("Hash của file kết quả tính trên byte gốc. Hash của code và config là hash byte trong commit git (LF); "
           "kiểm tra bằng git show <code_commit>:<path>.")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(root, path):
    return json.loads((root / path).read_text(encoding="utf-8"))


def git(root, *args):
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True)
    return done.returncode, done.stdout


def committed(root, ref, path):
    code, out = git(root, "show", f"{ref}:{path}")
    return out if code == 0 else None


def differs(root, ref, paths):
    bad = []
    for path in paths:
        file = root / path
        if not file.is_file() or committed(root, ref, path) != file.read_bytes():
            bad.append(path)
    return bad


def snapshot_problems(root, summary, rt, sna_cfg, embed_cfg):
    snap, receipt, env = summary["snapshot"], load(root, RECEIPT), rt["environment"]
    problems = []
    if receipt.get("locked") is not True:
        problems.append(f"{RECEIPT} chưa khóa (locked != true)")
    pairs = [("project_id", snap["project_id"], receipt["project_id"], env["project_id"]),
             ("snapshot_id", snap["snapshot_id"], receipt["snapshot_id"], env["snapshot_id"]),
             ("content_hash", snap["content_hash"], receipt["content_sha256"], env["content_hash"]),
             ("đường dẫn snapshot", snap["path"], receipt["snapshot_dir"], embed_cfg["input_dir"])]
    problems += [f"{name}: summary.json = {a}, {RECEIPT} = {b}, còn lại = {c}" for name, a, b, c in pairs if not a == b == c]
    if sna_cfg["snapshot"] != receipt["snapshot_dir"]:
        problems.append(f"{SNA_CONFIG}: snapshot = {sna_cfg['snapshot']}, khác {receipt['snapshot_dir']}")
    return problems


def output_problems(root, rt):
    problems = []
    for kind, folder, names, code, config in (("sna", SNA_DIR, SNA_FILES, SNA_CODE, SNA_CONFIG),
                                              ("embed", EMBED_DIR, EMBED_FILES, EMBED_CODE, EMBED_CONFIG)):
        recorded = rt[kind]
        if sorted(recorded["files"]) != sorted(names):
            problems.append(f"{kind}: danh sách file trong runtime_h8.json khác {sorted(names)}")
        for name in names:
            file = root / folder / name
            if not file.is_file() or sha(file.read_bytes()) != recorded["files"].get(name):
                problems.append(f"{folder}/{name} khác hash trong runtime_h8.json, hãy chạy lại src.analysis.runtime")
        current = {p: sha((root / p).read_bytes()) for p in code if (root / p).is_file()}
        if recorded["code"] != current or recorded["config"] != {"path": config, "sha256": sha((root / config).read_bytes())}:
            problems.append(f"{kind}: hash code hoặc config khác runtime_h8.json, hãy chạy lại src.analysis.runtime")
    return problems


def record_count(path):
    if path.suffix != ".csv":
        return None
    with path.open(encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def manifest(root, version, kind, folder, names, code, config, seed, info, commit, rt):
    libraries = {"python": rt["environment"]["python"], **rt["environment"]["libraries"]}
    env = rt["environment"]
    files = []
    for name in names:
        data = (root / folder / name).read_bytes()
        entry = {"path": name, "sha256": sha(data), "bytes": len(data)}
        if name.endswith(".csv"):
            entry["record_count"] = record_count(root / folder / name)
        files.append(entry)
    return {
        "version": version, "project_id": info["project_id"], "snapshot_id": info["snapshot_id"],
        "content_sha256": info["content_hash"], "code_commit": commit,
        "code": [{"path": p, "sha256": sha((root / p).read_bytes())} for p in code],
        "config": {"path": config, "sha256": sha((root / config).read_bytes())},
        "seed": seed, "libraries": libraries,
        "runtime": {"path": RUNTIME, "sha256": sha((root / RUNTIME).read_bytes()), "measured_at": env["measured_at"],
                    "total_s": rt[kind]["total_s"], "steps": rt[kind]["steps"], "cpu": env["cpu"], "ram_bytes": env["ram_bytes"]},
        "files": files, "hashing": HASHING,
    }


def run(root=ROOT):
    root = Path(root)
    bad = differs(root, "HEAD", TRACKED)
    if bad:
        raise SystemExit("LỖI: file chưa commit, khác HEAD hoặc không có trong HEAD: " + ", ".join(bad))
    summary, rt = load(root, f"{SNA_DIR}/summary.json"), load(root, RUNTIME)
    sna_cfg, embed_cfg = load(root, SNA_CONFIG), load(root, EMBED_CONFIG)
    problems = snapshot_problems(root, summary, rt, sna_cfg, embed_cfg) + output_problems(root, rt)
    if problems:
        raise SystemExit("LỖI: " + "; ".join(problems))
    code, out = git(root, "log", "-1", "--format=%H", "--", *TRACKED)
    commit = out.decode().strip()
    if code or not commit:
        raise SystemExit("LỖI: không tìm được code_commit")
    bad = differs(root, commit, TRACKED)
    if bad:
        raise SystemExit(f"LỖI: khác {commit} ở: " + ", ".join(bad))
    info = summary["snapshot"]
    seed, count = sna_cfg["seed"], sna_cfg["reference_networks"]
    eseed = embed_cfg["seed"]
    built = {
        SNA_DIR: manifest(root, "h9-b-1.0.0", "sna", SNA_DIR, SNA_FILES, SNA_CODE, SNA_CONFIG,
                          {"louvain": seed, "reference_networks": list(range(seed, seed + count))}, info, commit, rt),
        EMBED_DIR: manifest(root, "h12-b-1.0.0", "embed", EMBED_DIR, EMBED_FILES, EMBED_CODE, EMBED_CONFIG,
                            {"fastrp": list(range(eseed, eseed + embed_cfg["seed_count"])), "umap": eseed}, info, commit, rt),
    }
    paths = []
    for folder, content in built.items():
        path = root / folder / "manifest.json"
        path.write_bytes((json.dumps(content, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))
        paths.append(path)
    return paths, commit


if __name__ == "__main__":
    paths, commit = run()
    print(*paths, commit, sep="\n")
