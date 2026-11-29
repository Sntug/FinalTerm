"""Build the review draft from B's prereview CSV and the five locked non-gold abstract pools."""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from src.collect.common import REPO_ROOT
from .h7_inputs import prepare
from .rules import Extractor

DEFINITIONS = dict(line.split("|", 1) for line in """5|Synthesize an image of a scene from a previously unobserved viewpoint.
11|Learn a sequence of tasks or classes while retaining earlier capabilities.
16|Diffusion model with a transformer denoiser.
31|Adapt a trained model to the target distribution during inference.
34|Locate and classify objects in three-dimensional space.
35|Detect observations or regions that deviate from expected patterns.
36|Learn across distributed clients without pooling their raw training data.
37|Generate three-dimensional shapes, objects or scenes.
42|Train a continuous generative flow by matching a target velocity field, including rectified-flow formulations.
43|Use a pretrained diffusion score as a distillation signal for optimizing a representation.
48|Modify the content or appearance of an existing image.
49|Reduce the numerical precision of a model's parameters or activations.
50|Infer semantic content, events or relationships from a video.
55|Trainable adaptation module inserted into a pretrained model.
56|Guide diffusion sampling by combining conditional and unconditional predictions.
57|Self-supervised visual representation family including DINOv2 and DINOv3.
58|Adapt a pretrained model by updating a small fraction of its parameters.
59|Reduce a neural network by removing weights, filters or channels.
60|Match a person's identity across views or observations.
61|Generate a sequence of video frames from a condition or latent input.
62|Answer a natural-language question about an image.
66|Image classification benchmark using a reduced subset of ImageNet.
67|Generate a natural-language description of an image.
68|Structure reasoning into intermediate steps before the final answer.
69|Caltech-UCSD Birds benchmark for fine-grained bird recognition.
70|Adapt a model learned on a source domain to a target domain.
71|Learn to perform on domains unseen during training.
72|Locate a visual referent described by language.
74|Egocentric video dataset for understanding first-person activities.
76|Benchmark for evaluating compositional alignment of generated images with text prompts.
77|Learn multiple tasks using shared model parameters.
78|Semantic annotation benchmark for KITTI LiDAR sequences.
82|Identify temporal boundaries and labels of actions in a sequence.
84|FLUX generative image model family, including FLUX.1-dev.
85|Combine visual information from multiple input images into one output.
86|Recover a three-dimensional human body surface mesh from observations.
87|Learn from labeled bags of instances with incomplete instance-level labels.
88|Synthesize views or imagery with a learned rendering function.
89|Identify inputs drawn from outside the training distribution.
90|Generate a graph of scene entities and their semantic relationships.
91|Find correspondences or disparities between stereo views.
92|Answer a natural-language question using a video.
93|Estimate the location or pose of a camera relative to a scene.
94|Model environmental state and dynamics for prediction or simulation.
95|Train on adversarially perturbed examples to improve robustness.
96|Fine-tune a model to follow instructions using instruction-response data.
103|Transfer supervision between predictions or stages of the same model or model family.
104|Estimate a camera's position and orientation relative to a reference frame.
105|Retrieve images using a reference image together with a modifying query.
106|Encode an image in fewer bits for storage or transmission.
107|Render images with gradients available for optimizing scene or model parameters.
108|Optimize a policy directly using paired preferences over outputs.
109|Establish correspondences between visual features in different images.
110|Discover new categories while recognizing known categories in unlabeled data.
111|Optimize a policy using rewards normalized relative to a group of sampled outputs.
112|Condition inference on examples or instructions in the input context.
113|Reconstruct missing, masked or occluded visual content in images, videos or scenes.
114|Generate sequences of human or object movements from conditions such as text or speech.
115|Learn a predictor from training examples whose labels may be incorrect.
116|Represent a surface by signed distance to its boundary.
117|Synthesize the appearance of a person wearing a specified garment.
118|Retrieve a video from text or retrieve text relevant to a video.
119|Recover higher-resolution video from a lower-resolution sequence.""".splitlines())
REVIEW_SHA256 = "fa4cea7a0175c7c7f182cee91dcdc6e3c36ed7e9cd85d9860f849657623b3846"
OPTICAL = "task:optical-flow-estimation"
NOTES = {
    "G00002": "Nhận 256×256 và 512x512 như độ phân giải của ImageNet. Số đơn chưa xác định phiên bản.",
    "G00011": "Bỏ CL đứng riêng vì trùng contrastive learning.",
    "G00012": "Bỏ SD đứng riêng vì trùng self-distillation.",
    "G00026": "SAM đứng riêng bị loại nếu abstract có sharpness-aware.",
    "G00049": "Quantization ngắn cần ngữ cảnh lượng tử hóa trọng số hoặc kích hoạt của mô hình.",
    "G00055": "Adapter/adapters cần câu cho thấy gắn module vào mô hình đã huấn luyện.",
    "G00057": "Chỉ tính DINO theo họ biểu diễn tự giám sát. Loại detector và ca mơ hồ.",
    "G00058": "Bỏ PET đứng riêng vì trùng Part-wise Encoding Transformer.",
    "G00059": "Pruning ngắn cần ngữ cảnh cắt tỉa mạng. Loại tỉa dữ liệu hoặc token.",
    "G00084": "FLUX/Flux cần ngữ cảnh mô hình sinh ảnh. Loại công cụ augmentation trùng tên.",
    "G00095": "Chỉ tính huấn luyện chống ví dụ/tấn công/nhiễu đối kháng ở đầu vào. Loại căn phân phối, sinh ảnh và tối ưu fairness. Cần duyệt lại số bài trước đóng băng.",
    "G00096": "Cận dưới trước duyệt là 4 bài. Kiểm ngưỡng bằng tập paper_id sau gộp.",
    "G00098": "Hai bên giữ quyết định loại MLP.",
    "G00100": "Thử alias optical flow cho ID A4. Ngưỡng xét trên bài hỗ trợ alias ngắn; bảo toàn mục A4.",
    "G00103": "Kiểm ngưỡng sau gộp. Bỏ SD đứng riêng.",
    "G00104": "Cận dưới trước duyệt là 4 bài. Kiểm ngưỡng sau gộp.",
    "G00108": "Loại DPO dùng theo nghĩa diverse parameters optimization.",
    "G00109": "B xác nhận 2/5 bài gốc đúng nghĩa đối sánh ảnh. Loại theo duyệt chung.",
    "G00112": "Bỏ ICL đứng riêng vì trùng inverse compositional learning.",
    "G00113": "Kiểm ngữ cảnh bài toán inpainting. Đối chiếu từng paper_id trong 5 bài gốc.",
}
SHORT_BLOCK = {"cl", "sd", "pet", "icl", "ood", "vqa", "captioning"}
GROUP_KEYS = {"task": "tasks", "method": "methods", "dataset": "datasets"}


def write_json(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf8"))


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_groups(path):
    groups = defaultdict(list)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if int(row["merged_paper_count"]) >= 5:
                groups[row["group_id"]].append(row)
    if len(groups) != 119:
        raise ValueError("Expected the reviewed 119 groups")
    return dict(sorted(groups.items()))


def aliases(rows):
    forms = {s for r in rows for s in json.loads(r["surface_forms"])}
    forms.update(r["candidate_name"] for r in rows)
    # Keep the long form too when the evidence explicitly defines an acronym.
    for form in list(forms):
        expansion = re.fullmatch(r"(.+?)\s+\(([A-Za-z0-9-]+)\)", form)
        if expansion:
            forms.add(expansion[1])
    return sorted(forms, key=lambda s: (s.casefold(), s))


def prepare_catalog(groups):
    config = REPO_ROOT / "config"
    a4 = json.loads((config / "a4_dictionary.json").read_text("utf8"))
    b5 = json.loads((config / "b5_method_dictionary.json").read_text("utf8"))
    catalog = dict(version="v3", review_status="draft", tasks=a4["tasks"], methods=b5["methods"], datasets=a4["datasets"])
    entries = {e["id"]: e for key in GROUP_KEYS.values() for e in catalog[key]}
    base_ids = set(entries)
    group_ids = {}
    for gid, rows in groups.items():
        row = rows[0]
        eid = OPTICAL if gid == "G00100" else row["proposed_canonical_id"]
        if not eid or gid == "G00109":
            continue
        if eid in group_ids:
            raise ValueError("Duplicate entity group: " + eid)
        group_ids[eid] = gid
        if eid not in entries:
            entry = dict(id=eid, name=row["proposed_canonical_name"], aliases=[],
                         definition=DEFINITIONS[str(int(gid[1:]))])
            entries[eid] = entry
            catalog[GROUP_KEYS[eid.split(":")[0]]].append(entry)
        entry = entries[eid]
        additions = aliases(rows) + [entry["name"]]
        if gid == "G00084":
            additions.append("FLUX.1")
        if gid == "G00113":
            additions.append("inpainting")
        # Resolution is handled at the family mention; preserve the numeric-version guard.
        if gid == "G00002":
            additions = ["ImageNet"]
        seen = {s.casefold() for s in entry["aliases"]}
        for alias in additions:
            if alias.casefold() in seen | SHORT_BLOCK:
                continue
            seen.add(alias.casefold())
            entry["aliases"].append(alias)
        exact = list(entry.get("case_sensitive_aliases", []))
        for alias in entry["aliases"]:
            if re.fullmatch(r"[A-Za-z0-9]{2,7}", alias) and sum(c.isupper() for c in alias) >= 2:
                if alias not in exact and alias.casefold() != "flux":
                    exact.append(alias)
        if exact:
            entry["case_sensitive_aliases"] = exact
    return catalog, entries, group_ids, base_ids


def paper_cases(evidence):
    groups = defaultdict(list)
    for ev in evidence:
        if ev["group_id"] in NOTES:
            groups[ev["group_id"], ev["paper_id"]].append(ev)
    cases = []
    for (gid, pid), mentions in sorted(groups.items()):
        # Optical-flow review is about adding the short alias to an existing entry.
        tested = [e for e in mentions if e["evidence_text"].casefold() == "optical flow"] if gid == "G00100" else mentions
        accepted = [e for e in tested if e["counted"]]
        e = (accepted or tested or mentions)[0]
        reasons = sorted({x["reason"] for x in tested if x["reason"]})
        cases.append(dict(group_id=gid, paper_id=pid, in_prereview_examples=e["prereview_example"],
                          counted_for_review=bool(accepted), reason="" if accepted else " | ".join(reasons) or "existing_long_alias_only",
                          venue_edition=e["venue_edition"], text_version_id=e["text_version_id"],
                          start_char=e["start_char"], end_char=e["end_char"], evidence_text=e["evidence_text"],
                          context=e["context"]))
    return cases


def main(prereview, out):
    if hashlib.sha256(prereview.read_bytes()).hexdigest() != REVIEW_SHA256:
        raise ValueError("Group IDs and B decisions are bound to the reviewed prereview.csv")
    groups = load_groups(prereview)
    catalog, entries, group_ids, base_ids = prepare_catalog(groups)
    extractor = Extractor(catalog, "blank")
    examples = {gid: {e["paper_id"] for r in rows for e in json.loads(r["evidence_examples"])}
                for gid, rows in groups.items()}
    rejected = {gid: re.compile(r"(?<!\w)(?:" + "|".join(re.escape(s) for s in sorted(aliases(rows), key=len, reverse=True)) + r")(?!\w)", re.I)
                for gid, rows in groups.items() if gid not in group_ids.values()}
    raw, supported, short = defaultdict(set), defaultdict(set), set()
    sample, evidence = {}, []
    pool, snapshots = {}, {}
    source_graph = REPO_ROOT / "config/trend_graph.json"
    for edition in json.loads(source_graph.read_text("utf8"))["editions"]:
        pool_rows = prepare(REPO_ROOT, edition["name"], edition["h5_dir"] + "/snapshot_manifest.json", "candidates")
        pool[edition["name"]] = len(pool_rows)
        for paper in pool_rows:
            pid = paper["paper_id"]
            if pid in snapshots:
                raise ValueError("Duplicate paper " + pid)
            snapshots[pid] = paper["text_version_id"]
            text = paper["normalized_text"]
            def record(gid, start, end, reason, sentence):
                alias = text[start:end]
                raw[gid].add(pid)
                ev = dict(group_id=gid, paper_id=pid, venue_edition=edition["name"], source_record_id=paper["source_record_id"],
                          text_version_id=paper["text_version_id"], normalized_text_sha256=paper["normalized_text_sha256"],
                          start_char=start, end_char=end, evidence_text=alias, context=sentence,
                          counted=not reason, reason=reason or "", prereview_example=pid in examples[gid])
                if not reason:
                    supported[gid].add(pid)
                    sample.setdefault(gid, {k: ev[k] for k in ("paper_id", "text_version_id","normalized_text_sha256","start_char","end_char","evidence_text")})
                    if gid == "G00100" and alias.casefold() == "optical flow":
                        short.add(pid)
                evidence.append(ev)
            for mention, entity in extractor.mentions(text):
                gid = group_ids.get(entity["id"])
                if gid:
                    record(gid, mention.start_char, mention.end_char, extractor.meaning_error(mention, entity), mention.sent.text)
            for gid, pattern in rejected.items():
                for hit in pattern.finditer(text):
                    record(gid, hit.start(), hit.end(), "rejected_in_review", text[max(0, hit.start()-80):hit.end()+80])
    gold_path = REPO_ROOT / "data/gold/gold_set.csv"
    with gold_path.open(encoding="utf-8-sig", newline="") as stream:
        gold_ids = {r["paper_id"] for r in csv.DictReader(stream)}
    gold_overlap = len(gold_ids.intersection(snapshots))
    if gold_overlap or len(gold_ids) != 100:
        raise ValueError("Unexpected gold set or gold overlap")
    if len(pool) != 5 or set(pool.values()) != {330} or len(snapshots) != 1650:
        raise ValueError(f"Unexpected pool: {pool}")
    out.mkdir(parents=True, exist_ok=True)
    by_group = {g: e for e, g in group_ids.items()}
    ledger, changes, excluded_ids = [], [], set()
    for gid, rows in groups.items():
        r = rows[0]
        eid = by_group.get(gid)
        prior = r["proposed_decision"]
        decision = ("merge-into-existing" if eid in base_ids else "accept") if eid else "reject"
        note = NOTES.get(gid, "")
        if decision == "accept" and len(supported[gid]) < 5:
            decision = "reject"
            excluded_ids.add(eid)
            note += " Sau rà nghĩa, mục mới dưới ngưỡng 5 bài."
        if gid == "G00100" and len(short) < 5:
            decision = "reject"
            entries[eid]["aliases"] = [s for s in entries[eid]["aliases"] if s.casefold() != "optical flow"]
            note += " Alias ngắn dưới ngưỡng, giữ các alias A4."
        if eid not in base_ids and eid not in excluded_ids and gid in sample:
            entries[eid]["example"] = sample[gid]
        label = r["proposed_canonical_name"] or r["candidate_name"]
        flags = sorted({x["type_flag"] for x in rows if x["type_flag"]})
        aliases_final = entries[eid]["aliases"] if eid and eid not in excluded_ids else []
        count = len(short) if gid == "G00100" else len(supported[gid])
        rec = dict(group_id=gid, concept=label, prereview_decision=prior, draft_decision=decision,
                   canonical_id=eid if decision != "reject" else "", prior_lower=int(r["merged_count_lower_bound"]),
                   prior_upper=int(r["merged_paper_count"]), matched_papers=len(raw[gid]),
                   sample_papers=len(examples[gid]), sample_papers_supported=len(examples[gid] & supported[gid]) if eid else "",
                   supported_papers=len(supported[gid]) if eid else "", threshold_papers=count if eid else "",
                   denominator=len(snapshots), type_flag=" | ".join(flags), draft_aliases=json.dumps(aliases_final,ensure_ascii=False),
                   review_notes=note.strip() or r["reason"], prereview_reason=r["reason"])
        ledger.append(rec)
        if prior != decision or gid in NOTES:
            changes.append(dict(group_id=gid, concept=label, before=prior, after=decision,
                                change="đổi quyết định" if prior != decision else "xác nhận điều kiện/alias",
                                canonical_id=rec["canonical_id"], prereview_lower=rec["prior_lower"], prereview_upper=rec["prior_upper"],
                                matched_papers=rec["matched_papers"], papers=rec["threshold_papers"], denominator=len(snapshots),
                                action=rec["review_notes"]))
    for key in GROUP_KEYS.values():
        catalog[key] = [e for e in catalog[key] if e["id"] not in excluded_ids]
    cases = paper_cases(evidence)
    write_csv(out/"cases_for_B.csv", cases)
    write_csv(out/"g00095_recount.csv", [r for r in cases if r["group_id"] == "G00095"])
    write_csv(out/"review_119.csv", ledger)
    write_csv(out/"review_for_B.csv", changes)
    write_json(out/"a_trend_dictionary_v3.draft.json", catalog)
    with (out/"evidence.jsonl").open("w",encoding="utf8",newline="\n") as stream:
        for ev in evidence:
            stream.write(json.dumps(ev, ensure_ascii=False) + "\n")
    write_json(out/"summary.json", dict(status="draft", pool=pool, papers=len(snapshots), gold_overlap=gold_overlap, gold_papers=len(gold_ids),
               prereview_sha256=hashlib.sha256(prereview.read_bytes()).hexdigest(),
               gold_sha256=hashlib.sha256((REPO_ROOT/"data/gold/gold_set.csv").read_bytes()).hexdigest(),
               inputs_sha256=hashlib.sha256(json.dumps(sorted(snapshots.items())).encode()).hexdigest(),
               decisions=dict(Counter(r["draft_decision"] for r in ledger)), review_rows_for_B=len(changes),
               decision_changes=sum(r["before"] != r["after"] for r in changes),
               evidence_rows=len(evidence), optical_flow_short_papers=len(short),
               rule_file_sha256={p: hashlib.sha256((REPO_ROOT / p).read_bytes()).hexdigest()
                                 for p in ("src/nlp/rules.py", "src/nlp/v3_terms.py", "src/nlp/v3_review.py")},
               dictionary_sha256=hashlib.sha256((out/"a_trend_dictionary_v3.draft.json").read_bytes()).hexdigest()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prereview", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT/"outputs/trend/v3_draft")
    args = parser.parse_args()
    main(args.prereview, args.output_dir)
