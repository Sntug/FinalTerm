"""Final-round span/role rules and frozen inference shard integrity."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from src.nlp.dev_slm import hash_bytes, save
from src.nlp.rules import Extractor
from src.nlp.evaluate_dev import ner_key, predict
from src.nlp.postprocess_v1 import normalize, predict_round1
from src.nlp import slm_shards as shards


class PostprocessTest(unittest.TestCase):
    def setUp(self):
        self.ex=Extractor(dict(version="v3",tasks=[
            dict(id="task:test-time-adaptation",name="Test-Time Adaptation",aliases=["test time adaptation"]),
            dict(id="task:image-generation",name="Image Generation",aliases=["image generation"])],
            methods=[dict(id="method:transformer",name="Transformer",aliases=["Transformer"]),
                     dict(id="method:diffusion-model",name="Diffusion Model",aliases=["diffusion model"])]),"blank")

    def paper(self,text):
        return dict(paper_id="p",text_version_id="v",normalized_text=text)

    def row(self,text,surface,label="Method",id=""):
        start=text.index(surface)
        return dict(paper_id="p",text_version_id="v",start_char=start,end_char=start+len(surface),
            evidence_text=surface,entity_type=label,entity_id=id,relation_type="")

    def test_definition_split_repeated_acronym_exact_offsets(self):
        text="We propose Novel Solver method (NS). NS works."
        r=self.row(text,"Novel Solver method (NS)")
        rows=normalize({ner_key(r):r},[self.paper(text)],self.ex)
        self.assertEqual([v["evidence_text"] for v in rows.values()],["Novel Solver","NS","NS"])
        for row in rows.values():
            self.assertEqual(text[row["start_char"]:row["end_char"]],row["evidence_text"])
            self.assertFalse(row["entity_id"])

    def test_internal_acronym_and_semantic_modifiers_preserved(self):
        text="zero-shot image generation and Out-of-Distribution (OOD) detection."
        a=self.row(text,"zero-shot image generation","Task")
        b=self.row(text,"Out-of-Distribution (OOD) detection","Task")
        rows=normalize({ner_key(a):a,ner_key(b):b},[self.paper(text)],self.ex)
        self.assertEqual({r["evidence_text"] for r in rows.values()},
                         {"zero-shot image generation","Out-of-Distribution (OOD) detection"})

    def test_semantic_model_noun_preserved(self):
        text="We use diffusion model."
        r=self.row(text,"diffusion model",id="method:diffusion-model")
        rows=normalize({ner_key(r):r},[self.paper(text)],self.ex)
        self.assertEqual(next(iter(rows.values()))["evidence_text"],"diffusion model")

    def test_context_method_null_and_generic_dataset_removed(self):
        text="We use regression as a test time adaptation on OOD datasets."
        a=self.row(text,"test time adaptation","Task","task:test-time-adaptation")
        b=self.row(text,"OOD datasets","Dataset")
        rows=normalize({ner_key(a):a,ner_key(b):b},[self.paper(text)],self.ex)
        r=next(iter(rows.values()))
        self.assertEqual((len(rows),r["entity_type"],r["entity_id"]),(1,"Method",""))

    def test_technical_terms_are_opt_in_and_never_get_ids(self):
        text="We use linear regression."
        self.assertFalse(normalize({},[self.paper(text)],self.ex))
        rows=normalize({},[self.paper(text)],self.ex,technical=True)
        self.assertEqual(next(iter(rows.values()))["entity_id"],"")

    def test_comparison_role_blocked(self):
        text="Similar to Transformer, this paper studies a model."
        paper=self.paper(text);row=self.row(text,"Transformer",id="method:transformer")
        row["relation_type"]="USES_METHOD"
        _,rel,_=predict_round1(predict(self.ex,[paper]),{ner_key(row):row},[paper],self.ex,technical=False)
        self.assertFalse(rel)


class ShardTest(unittest.TestCase):
    def setUp(self):
        # Stub platform lookup itself: mocking subprocess globally can break platform on macOS.
        platform_stub=patch.object(shards.platform,"platform",return_value="fixture-platform")
        platform_stub.start()
        self.addCleanup(platform_stub.stop)
        self.spec=dict(model="fixture",model_digest="a"*64,
            options=dict(temperature=0,seed=1,num_ctx=4096,num_predict=1536),
            retry_policy=dict(num_ctx=8192,num_predict=3072),
            system="fixture",prefix="TARGET:\n",schema={"type":"object"},
            cache_key_prefix="dev-t2-v4:")
        self.h="f"*64
        self.papers=[dict(paper_id=f"p{i}",text_version_id=f"v{i}",
            normalized_text_sha256=hash_bytes(b"Hello."),normalized_text="Hello.",venue_edition="E")
            for i in range(4)]
        self.machine=dict(machine_id="fixture",live_model_digest="a"*64,backend_declared="CPU")
        self.ex=Extractor(dict(version="v3"),"blank")

    def test_shards_disjoint_balanced_and_complete(self):
        ps=[dict(p,venue_edition="E"+str(i%2)) for i,p in enumerate(self.papers*3)]
        a=shards.select(ps,0,2);b=shards.select(ps,1,2)
        self.assertEqual(len(a)+len(b),len(ps))
        with self.assertRaises(ValueError):shards.select(ps,2,2)

    def fake(self,prompt,cache_key,*,schema,system,config):
        key=hash_bytes(json.dumps([cache_key,prompt,self.spec["model_digest"]],ensure_ascii=False).encode())
        rec=dict(key=key,model="fixture",model_digest="a"*64,
            params=dict(schema=schema,system=system,options={k:config[k] for k in self.spec["options"]},think=False),
            response="{}",done_reason="stop",metrics=dict(prompt_eval_count=20,eval_count=20))
        save(Path(config["cache_dir"])/(key+".json"),rec)
        return rec

    def contexts(self):
        from contextlib import ExitStack
        stack=ExitStack()
        stack.enter_context(patch.object(shards,"verify_freeze",return_value=(self.spec,self.h)))
        stack.enter_context(patch.object(shards,"inventory",return_value=self.papers))
        stack.enter_context(patch.object(shards,"read",wraps=shards.read))
        stack.enter_context(patch.object(shards,"Extractor",return_value=self.ex))
        stack.enter_context(patch.object(shards,"machine",return_value=self.machine))
        stack.enter_context(patch.object(shards.client,"load_config",return_value=dict(
            host="http://localhost:11434",model_digests={"fixture":"a"*64})))
        stack.enter_context(patch.object(shards.client,"live_digest",return_value="a"*64))
        stack.enter_context(patch.object(shards.client,"generate",side_effect=self.fake))
        return stack

    def test_run_resume_merge_tamper_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp,self.contexts():
            root=Path(tmp);(root/shards.DICTIONARY).parent.mkdir(parents=True)
            save(root/shards.DICTIONARY,dict(version="v3"))
            # Avoid Git subprocess in a synthetic fixture.
            with patch.object(shards.subprocess,"check_output",return_value="fixture"):
                a=root/"a";b=root/"b"
                partial=shards.run(root,a,"all",0,2,"fixture","CPU",limit=1)
                self.assertEqual(partial["processed"],1)
                shards.run(root,a,"all",0,2,"fixture","CPU")
                with patch.object(shards.client,"generate",side_effect=AssertionError("duplicate inference")):
                    self.assertEqual(shards.run(root,a,"all",0,2,"fixture","CPU")["processed"],2)
                with self.assertRaisesRegex(ValueError,"another machine"):
                    shards.run(root,a,"all",0,2,"other","CPU")
                with self.assertRaises((FileNotFoundError,ValueError)):
                    shards.merge(root,[a],root/"missing")
                shards.run(root,b,"all",1,2,"fixture","CPU")
                result=shards.merge(root,[a,b],root/"merged")
                self.assertEqual(result["papers"],4)
                with self.assertRaisesRegex(ValueError,"Duplicate"):
                    shards.merge(root,[a,a],root/"duplicate")
                row=shards.read(a/"papers"/shards.entry_name("p0"))
                cache=a/"cache"/(row["attempts"][0]["cache_key"]+".json")
                cache.write_bytes(cache.read_bytes()+b" ")
                with self.assertRaisesRegex(ValueError,"hash mismatch"):
                    shards.validate_entry(a,row,self.spec,self.h,self.papers[0])

    def test_test_inputs_require_explicit_inference_permission(self):
        from src.nlp.h7_inputs import prepare
        with self.assertRaises(ValueError):
            prepare(Path("missing"),"E","manifest","all")
        with self.assertRaises(ValueError):
            prepare(Path("missing"),"E","manifest","test")

    def make_reference(self, folder, paper, retry):
        prompt=self.spec["prefix"]+shards.numbered(self.ex,paper["normalized_text"])
        attempts=[]
        for i in range(2 if retry else 1):
            keytext=self.spec["cache_key_prefix"]+paper["text_version_id"]+(":retry-long" if i else "")
            key=hash_bytes(json.dumps([keytext,prompt,self.spec["model_digest"]],ensure_ascii=False).encode())
            opts=dict(self.spec["options"])
            if i:opts.update(self.spec["retry_policy"])
            valid=not (retry and i==0)
            record=dict(key=key,model=self.spec["model"],model_digest=self.spec["model_digest"],
                params=dict(schema=self.spec["schema"],system=self.spec["system"],options=opts,think=False),
                response="{}" if valid else "{",done_reason="stop" if valid else "length",
                metrics=dict(prompt_eval_count=20,eval_count=20))
            path=folder/"cache"/(key+".json");save(path,record)
            attempts.append(dict(cache_key=key,cache_sha256=hash_bytes(path.read_bytes()),valid=valid))
        return dict(paper_id=paper["paper_id"],text_version_id=paper["text_version_id"],
            normalized_text_sha256=paper["normalized_text_sha256"],prompt_sha256=hash_bytes(prompt.encode()),
            attempts=attempts,cache_key=attempts[-1]["cache_key"],cache_sha256=attempts[-1]["cache_sha256"])

    def test_reference_rejects_tampered_hash_and_text_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref=Path(tmp);paper=self.papers[0]
            binding=self.make_reference(ref,paper,True)
            self.assertEqual(shards.reference_response(ref,binding,paper,self.spec)["response"],"{}")
            with self.assertRaisesRegex(ValueError,"input binding"):
                shards.reference_response(ref,dict(binding,text_version_id="wrong"),paper,self.spec)
            path=ref/"cache"/(binding["cache_key"]+".json")
            path.write_bytes(path.read_bytes()+b" ")
            with self.assertRaisesRegex(ValueError,"hash/key"):
                shards.reference_response(ref,binding,paper,self.spec)

    def test_compare_dev_handles_retry_differences_in_both_directions(self):
        papers=[dict(self.papers[0],paper_id=f"p{i:02d}",text_version_id=f"v{i}") for i in range(25)]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);ref=root/"outputs/trend/dev_evaluation/slm_v4_qwen3_4b";peer=root/"peer"
            save(root/shards.DICTIONARY,dict(version="v3"))
            manifest=[self.make_reference(ref,p,retry=i==1) for i,p in enumerate(papers)]
            save(ref/"progress.json",dict(completed=25,papers=manifest))
            save(peer/"bundle.json",dict(scope="dev",shard_count=1,inputs=shards.bindings(papers)))
            for i,p in enumerate(papers):
                # Peer retries for p00; A retries for p01. Keys cannot be borrowed across devices.
                save(peer/"papers"/shards.entry_name(p["paper_id"]),dict(
                    status="ok",machine=self.machine,
                    attempts=[dict(cache_key="peer-retry" if i==0 else "peer-base")]))
            with patch.object(shards,"verify_freeze",return_value=(self.spec,self.h)), \
                 patch("src.nlp.evaluate_dev.load_dev",return_value=([],papers)), \
                 patch.object(shards,"Extractor",return_value=self.ex), \
                 patch.object(shards,"validate_entry",return_value=dict(response="{}",done_reason="stop")), \
                 patch("src.nlp.dev_slm.parse_predictions",return_value=({}, {}, [])), \
                 patch("src.nlp.evaluate_dev.predict",return_value=({}, {})), \
                 patch("src.nlp.postprocess_v1.predict_round1",return_value=({}, {}, {})), \
                 patch.object(shards.client,"generate",side_effect=AssertionError("Model must not run")):
                result=shards.compare_dev(root,peer,root/"comparison.json")
            self.assertEqual((result["response_equal"],result["response_different"]),(25,0))


if __name__=="__main__":unittest.main()
