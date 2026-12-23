"""Opt-in, local-only NLI. Never downloads or upgrades a requirement's status."""
import os
from pathlib import Path
from functools import lru_cache
from app.schemas.common import Status, SemanticSupport
from app.schemas.response import Requirement, VerificationCheck
from threading import Lock
_NLI_LOCK=Lock()

@lru_cache(maxsize=1)
def load_model(path):
    if not Path(path).is_dir(): raise ValueError("NLI requires an existing local model directory")
    from transformers import AutoTokenizer, AutoModelForSequenceClassification
    import torch
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForSequenceClassification.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True).eval().cpu()
    labels={int(k):str(v).lower() for k,v in model.config.id2label.items()}
    if set(labels.values())!={"entailment","contradiction","neutral"}: raise ValueError("Explicit NLI label mapping required")
    def classify(premise,hypothesis):
        inputs=tok(premise,hypothesis,return_tensors="pt",truncation=True,max_length=384)
        with torch.inference_mode():
            probabilities=model(**inputs).logits.softmax(dim=-1)[0]
        index=int(probabilities.argmax())
        return labels[index] if float(probabilities[index])>=0.8 else "neutral"
    return classify

def review(requirements, path=None, classifier=None):
    path=path or os.getenv("BRIEFREADY_NLI_MODEL")
    if not path and classifier is None: return requirements,"deterministic_only"
    try:
        if classifier is None:
            with _NLI_LOCK:
                classifier=load_model(path)
    except Exception:
        return requirements,"local_nli_unavailable_deterministic_fallback"
    out=[]
    count=0
    failed=False
    for r in requirements:
        if r.status!=Status.CONFIRMED or count>=12:
            out.append(r); continue
        count+=1
        evidence=" ".join(e.backend.matched_text or e.quote for e in r.evidence if e.backend.verified)
        claim=r.title + (" "+r.description if r.description else "")
        try:
            with _NLI_LOCK:
                decision=classifier(evidence,claim)
        except Exception:
            failed=True
            out.append(r); continue
        check=VerificationCheck(check="local_nli",result="passed" if decision=="entailment" else "failed" if decision=="contradiction" else "inconclusive",reason="Local NLI returned "+str(decision)+". Model results are not contractual proof.")
        if decision=="entailment":
            out.append(r.model_copy(update={"verification_checks":[*r.verification_checks,check]}));continue
        data=r.model_dump()
        data.update(verification_checks=[*r.verification_checks,check],status=Status.UNCLEAR,semantic_support=SemanticSupport.WEAK,verification_warning="Local NLI did not support this proposal; review required.",clarification_needed="Can the client confirm the exact intended requirement?")
        out.append(Requirement.model_validate(data))
    mode="local_nli_partial_fallback" if failed else "local_nli_up_to_12_confirmed_candidates"
    return out,mode
