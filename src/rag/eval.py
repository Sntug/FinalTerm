import argparse
import csv
import json
from pathlib import Path

from app.lib.data import ROOT, _driver

from . import data, engine

COLUMNS = ["id", "group", "lang", "question", "intent_expected", "intent_got", "expected", "correct_auto",
           "correct_manual", "sources_ok_auto", "sources_manual", "latency_s", "fixture", "note"]


def read_questions(path):
    return [json.loads(line) for line in Path(path).read_text("utf-8").splitlines() if line.strip()]


def expected_values(oracle, store):
    if oracle.get("empty"):
        return []
    if "table" in oracle:
        frame = store.table(oracle["table"])
        if "query" in oracle:
            query = oracle["query"]
            if "topic" in oracle:
                query = query.replace("{topic}", expected_values(oracle["topic"], store)[0])
            frame = frame.query(query)
        # Mixed H10b leader types leave community_id null for non-groups.
        # Missing values are not oracle answers and must not consume top-k.
        frame = frame.dropna(subset=[oracle["column"]])
        if "sort" in oracle:
            frame = frame.sort_values(oracle["sort"], ascending=False, key=abs if oracle.get("abs") else None,
                                      kind="stable")
        return [str(value) for value in frame[oracle["column"]].head(oracle.get("top", len(frame)))]
    params = {"project_id": store.config["project_id"]}
    if "community" in oracle:
        members = store.table("communities")
        params["author_ids"] = sorted(members[members.community_id == oracle["community"]].author_id)
    with _driver().session(database="neo4j") as session:
        rows = session.execute_read(lambda tx: [dict(r) for r in tx.run(oracle["cypher"], **params)])
    return [str(row[oracle["column"]]) for row in rows]


def score(item, store_factory, slm, explain):
    context, latency, answer = {}, 0.0, None
    for question in item["turns"]:
        answer = engine.ask(question, context, store=store_factory(), slm=slm, explain=explain)
        context, latency = answer["context"], answer["latency_s"]
    note, expected, correct, sources_ok = "", [], "", int(not answer["violations"])
    try:
        expected = expected_values(item["oracle"], store_factory())
        found = all(value in answer["text"] for value in expected)
        if item["oracle"].get("empty"):
            found = not answer["answered"] and not answer["paper_ids"]
        elif not expected:
            found = False
            note = "oracle trả rỗng"
        correct = int(found and answer["intent"] == item["expected_intent"])
    except data.NoTable as error:
        correct, sources_ok, note = "", "", f"chưa chấm được do thiếu {error.source}"
    except Exception as error:
        note = f"không chạy được oracle ({type(error).__name__})"
    row = {"id": item["id"], "group": item["group"], "lang": item["lang"], "question": item["turns"][-1],
           "intent_expected": item["expected_intent"], "intent_got": answer["intent"],
           "expected": " ".join(expected), "correct_auto": correct, "correct_manual": "",
           "sources_ok_auto": sources_ok, "sources_manual": "", "latency_s": latency,
           "fixture": answer["fixture"], "note": note}
    return row, {"id": item["id"], **{key: value for key, value in answer.items() if key != "graph"}}


def run(questions, out_dir, store_factory=data.Store, slm=None, explain=False):
    results = [score(item, store_factory, slm, explain) for item in questions]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "scores.csv", "w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, COLUMNS)
        writer.writeheader()
        writer.writerows(row for row, _ in results)
    (out / "answers.jsonl").write_text(
        "".join(json.dumps(answer, ensure_ascii=False, default=str) + "\n" for _, answer in results), "utf-8")
    rows = [row for row, _ in results]
    latencies = [row["latency_s"] for row in rows]
    groups = {}
    for row in rows:
        group = groups.setdefault(row["group"], {"n": 0, "auto_correct": 0})
        group["n"] += 1
        group["auto_correct"] += row["correct_auto"] == 1
    summary = {"n": len(rows), "auto_correct": sum(row["correct_auto"] == 1 for row in rows),
               "sources_ok": sum(row["sources_ok_auto"] or 0 for row in rows),
               "not_scored": sum(row["correct_auto"] == "" for row in rows), "by_group": groups,
               "latency_mean_s": round(sum(latencies) / len(latencies), 3), "latency_max_s": max(latencies),
               "any_fixture": any(row["fixture"] for row in rows), "explain": explain}
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", "utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("questions", nargs="*", default=[str(ROOT / "src/rag/questions_B.jsonl")])
    parser.add_argument("--out", default=str(ROOT / "outputs/trend/rag"))
    parser.add_argument("--explain", action="store_true")
    args = parser.parse_args()
    slm = None
    if args.explain:
        from src import slm
    questions = [item for path in args.questions for item in read_questions(path)]
    print(json.dumps(run(questions, args.out, slm=slm, explain=args.explain), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
