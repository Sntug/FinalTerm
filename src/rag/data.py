import csv
import json
from pathlib import Path

import pandas as pd

from app.lib.data import ROOT, table_rel, run_cypher
from app.lib.release import active_release

CONFIG_PATH = ROOT / active_release(ROOT)["b_rag"]
TOPIC = {"topic_id", "topic_name", "topic_type"}
PAIR = {"conference", "edition_from", "edition_to"}
COUNTS = {"x_from", "n_from", "x_to", "n_to"}
REQUIRED = {
    "topic_share": TOPIC | {"venue_edition", "x", "n", "share"},
    "topic_change": TOPIC | PAIR | COUNTS | {"delta_pp", "label"},
    "emerging": TOPIC | PAIR | COUNTS | {"is_candidate"},
    "venue_gap_2025": TOPIC | {"x_cvpr", "n_cvpr", "x_iccv", "n_iccv", "gap_pp", "label"},
    "comparability": PAIR | {"passed", "reason"},
    "topic_leaders": {"venue_edition", "topic_id", "community_id"},
    "communities": {"author_id", "community_id"},
    "group_ranking": {"venue_edition", "community_id", "core_author_id"},
    "kcore": {"author_id", "name", "community_id", "is_community_core"},
    "pagerank_author": {"author_id", "name"},
}


SOURCES = {"topic_leaders": "H10b"}
H10A = {"topic_share", "topic_change", "emerging", "venue_gap_2025", "comparability"}


class Missing(Exception):
    pass


class NoTable(Missing):
    def __init__(self, message, source):
        super().__init__(message)
        self.source = source


def as_bool(value):
    return str(value).strip().lower() in {"true", "1", "1.0"}


def join_reason(value):
    if not isinstance(value, str) or not value.strip():
        return ""
    try:
        items = json.loads(value)
    except ValueError:
        return value
    return "; ".join(map(str, items)) if isinstance(items, list) else value


def load_config(path=None, root=ROOT):
    target = Path(path) if path is not None else (Path(root) / active_release(root)["b_rag"])
    return json.loads(target.read_text("utf-8"))


class Store:
    def __init__(self, config=None, root=ROOT, runner=run_cypher):
        self.root, self.runner, self.used, self.names = Path(root), runner, [], None
        self.config = config or load_config(root=self.root)

    def fixture(self, filename):
        path = self.root / self.config["fixture_dir"] / filename
        return path if self.config["use_fixtures"] and path.exists() else None

    def log(self, name, path, fixture, **params):
        entry = {"name": name, "path": str(path.relative_to(self.root)), "fixture": fixture, "params": params}
        if entry not in self.used:
            self.used.append(entry)

    def table(self, name):
        rel = table_rel(name, self.root)
        path = self.root / rel
        fixture = False
        if not path.exists():
            path, fixture = self.fixture(path.name), True
            if path is None:
                source = SOURCES.get(name) or ("H10a" if name in H10A else name)
                raise NoTable(f"chưa có dữ liệu: thiếu bảng {rel}"
                              + (f" ({SOURCES[name]})" if name in SOURCES else ""), source)
        frame = pd.read_csv(path, encoding="utf-8-sig").rename(columns=self.config["columns"].get(name, {}))
        if PAIR <= REQUIRED[name] and "conference" not in frame and {"edition_from", "edition_to"} <= set(frame):
            frame["conference"] = frame.edition_from.astype(str).str.replace(r"\d{4}$", "", regex=True)
            after = frame.edition_to.astype(str).str.replace(r"\d{4}$", "", regex=True)
            frame = frame[after == frame.conference].copy()
        absent = REQUIRED[name] - set(frame.columns)
        if absent:
            raise Missing(f"bảng {name} thiếu cột {', '.join(sorted(absent))} (khai báo đổi tên trong config/b_rag.json)")
        for column in {"comparability": ["passed"], "emerging": ["is_candidate"]}.get(name, []):
            frame[column] = frame[column].map(as_bool)
        if name == "comparability":
            frame["reason"] = frame.reason.map(join_reason)
        if name == "venue_gap_2025" and {"left", "right"} <= set(frame.columns):
            if not ((frame.left == "CVPR2025") & (frame.right == "ICCV2025")).all():
                raise Missing("bảng venue_gap_2025 phải có left = CVPR2025 và right = ICCV2025 "
                              "(gap_pp = CVPR − ICCV); dữ liệu hiện tại khác")
        self.log(name, path, fixture)
        return frame

    def snapshot_id(self):
        sna_rel = active_release(self.root)["sna_summary"]
        try:
            snapshot = json.loads((self.root / sna_rel).read_text("utf-8"))["snapshot"]
            snapshot_id = snapshot["snapshot_id"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise Missing(f"không đọc được snapshot_id từ {sna_rel}") from error
        if snapshot.get("project_id") != self.config["project_id"]:
            raise Missing(f"snapshot trong {sna_rel} thuộc dự án khác")
        return snapshot_id

    def query(self, name, **params):
        path = self.root / "queries" / f"{name}.cypher"
        rename = self.config["columns"].get(name, {})
        if path.exists():
            if active_release(self.root).get("name") == "v5" and not self.config["use_fixtures"]:
                snapshot_id = self.snapshot_id()
                try:
                    binding = self.runner("rag_snapshot_binding", project_id=self.config["project_id"], snapshot_id=snapshot_id)
                except Exception as error:
                    raise Missing("không kiểm được snapshot Neo4j; cần kết nối DB v5") from error
                if (len(binding) != 1 or not binding[0].get("total")
                        or binding[0]["total"] != binding[0].get("matching")):
                    raise Missing("Neo4j khác snapshot v5; truy vấn bị tắt để tránh trộn số liệu")
                self.log("rag_snapshot_binding", self.root / "queries/rag_snapshot_binding.cypher", False, snapshot_id=snapshot_id)
            if "$snapshot_id" in path.read_text("utf-8"):
                params["snapshot_id"] = self.snapshot_id()
            try:
                rows = self.runner(name, project_id=self.config["project_id"], **params)
            except Exception as error:
                raise Missing(f"không chạy được truy vấn {name} trên Neo4j ({type(error).__name__})") from error
            self.log(name, path, False, **params)
        else:
            path = self.fixture(f"{name}.json")
            if path is None:
                raise Missing(f"chưa có truy vấn queries/{name}.cypher")
            rows = [row for row in json.loads(path.read_text("utf-8"))
                    if row["topic_id"] == params.get("topic_id") and row["venue_edition"] == params.get("venue_edition")]
            if not rows:
                raise Missing(f"dữ liệu mẫu của {name} không có chủ đề hoặc kỳ này")
            rows = rows[:params.get("limit", len(rows))]
            self.log(name, path, True, **params)
        return [{rename.get(key, key): value for key, value in row.items()} for row in rows]

    def lexicon(self):
        if self.names is None:
            self.names = self.read_lexicon()
        return self.names

    def read_lexicon(self):
        topics = {}

        def add(topic_id, name, kind, aliases=()):
            entry = topics.setdefault(topic_id, {"name": name, "type": kind, "aliases": set()})
            entry["aliases"] |= {name, *aliases}

        for relative in self.config["lexicon"]:
            path = self.root / relative
            if path.exists():
                with open(path, encoding="utf-8-sig", newline="") as stream:
                    for row in csv.DictReader(stream):
                        if row["label"] in ("Task", "Method", "Dataset"):
                            properties = json.loads(row.get("properties_json") or "{}")
                            add(row["id"], row["name"], row["label"], properties.get("aliases", []))
                break
        peek = Store(self.config, self.root, self.runner)
        try:
            for row in peek.table("topic_share").itertuples():
                add(row.topic_id, row.topic_name, row.topic_type)
        except Missing:
            pass
        authors = {}
        try:
            frame = peek.table("pagerank_author")
            for author_id, name in zip(frame["author_id"], frame["name"]):
                authors.setdefault(str(name).casefold(), []).append(author_id)
        except Missing:
            pass
        return {"topics": topics, "authors": authors}
