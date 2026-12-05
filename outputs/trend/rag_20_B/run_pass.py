import sys, json, time, copy, hashlib, platform, subprocess
from pathlib import Path
from src.rag import data, eval as ev, engine
from src import slm as slm_mod

mode, out = sys.argv[1], Path(sys.argv[2])
if out.exists() and any(out.iterdir()):
    raise SystemExit("out not empty")
root = Path.cwd()
questions = [q for p in ("quality/rag/questions_A.jsonl", "src/rag/questions_B.jsonl") for q in ev.read_questions(p)]
config = data.load_config()
calls = []
class Proxy:
    def generate_text(self, *a, **k):
        t = time.perf_counter(); r = slm_mod.generate_text(*a, **k); calls.append(("text", round(time.perf_counter() - t, 3))); return r
    def generate_json(self, *a, **k):
        t = time.perf_counter(); r = slm_mod.generate_json(*a, **k); calls.append(("json", round(time.perf_counter() - t, 3))); return r
explain = mode == "slm"
proxy = None
if explain:
    config = copy.deepcopy(config)
    config["slm"] = {"cache_dir": str(out / "slm_cache")}
    proxy = Proxy()
started = time.time()
summary = ev.run(questions, out, store_factory=lambda: data.Store(config), slm=proxy, explain=explain)
(out / "_calls.json").write_text(json.dumps({"started_epoch": started, "ended_epoch": time.time(), "calls": calls}))
print(json.dumps(summary, ensure_ascii=False, indent=1)); print(len(calls), "invocations")
