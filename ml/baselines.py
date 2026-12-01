"""Lazy multilingual sentence similarity baselines."""
def similarity(model_name, original, simplified):
    try:
        from sentence_transformers import SentenceTransformer,util
    except ImportError as e: raise RuntimeError('Install backend[ml] for sentence-transformers baselines') from e
    model=SentenceTransformer(model_name); score=float(util.cos_sim(model.encode(original),model.encode(simplified)).item())
    return {"cosine":score,"display_score":max(1.,min(10.,1.+9.*(score+1.)/2.)),"normalization":"cosine mapped to 1–10 for comparison only; not human calibrated"}
def batch_similarity(model_name, originals, simplified):
    try:
        from sentence_transformers import SentenceTransformer,util
    except ImportError as e:raise RuntimeError('Install backend[ml] for sentence-transformers baselines') from e
    model=SentenceTransformer(model_name);a=model.encode(originals,convert_to_tensor=True,show_progress_bar=True);b=model.encode(simplified,convert_to_tensor=True,show_progress_bar=True)
    cos=util.cos_sim(a,b).diag().cpu().tolist()
    return [max(1.,min(10.,1.+9.*float(x+1.)/2.)) for x in cos]
MODELS={"mpnet":"sentence-transformers/paraphrase-multilingual-mpnet-base-v2","labse":"sentence-transformers/LaBSE"}
