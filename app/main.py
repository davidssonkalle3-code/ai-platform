import os, glob, json, boto3, httpx, numpy as np
from fastapi import FastAPI, HTTPException
from pypdf import PdfReader

app = FastAPI(title="ai-platform-api")
S3 = os.environ["S3_ENDPOINT"]
OLLAMA = os.environ["OLLAMA_URL"]
INDEX = "/data/index.json"
EMBED = "nomic-embed-text"
state = {"chunks": [], "vecs": None}

def s3():
    return boto3.client("s3", endpoint_url=S3,
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"])

def embed(texts):
    r = httpx.post(f"{OLLAMA}/api/embed", timeout=300,
                   json={"model": EMBED, "input": texts})
    r.raise_for_status()
    return np.array(r.json()["embeddings"], dtype="float32")

def chunk(text, size=1000, overlap=150):
    text = " ".join(text.split())
    return [text[i:i + size] for i in range(0, len(text), size - overlap) if text[i:i + size].strip()]

def load():
    if os.path.exists(INDEX):
        d = json.load(open(INDEX))
        state["chunks"] = d["chunks"]
        state["vecs"] = np.array(d["vecs"], dtype="float32")

load()

@app.get("/health")
def health():
    return {"status": "ok", "chunks": len(state["chunks"])}

@app.get("/datasets")
def datasets(bucket: str = "datasets"):
    r = s3().list_objects_v2(Bucket=bucket)
    return [o["Key"] for o in r.get("Contents", [])]

@app.post("/generate")
def generate(prompt: str, model: str = "llama3.2:3b"):
    r = httpx.post(f"{OLLAMA}/api/generate", timeout=120,
                   json={"model": model, "prompt": prompt, "stream": False})
    r.raise_for_status()
    return {"response": r.json()["response"]}

@app.post("/index")
def index():
    chunks = []
    for f in sorted(glob.glob("/data/**/*.pdf", recursive=True)):
        text = "".join((p.extract_text() or "") for p in PdfReader(f).pages)
        chunks += [{"source": os.path.basename(f), "text": c} for c in chunk(text)]
    if not chunks:
        raise HTTPException(400, "Ingen text hittades. PDF:en kan vara inskannad (bilder).")
    vecs = np.vstack([embed([c["text"] for c in chunks[i:i + 16]]) for i in range(0, len(chunks), 16)])
    state["chunks"], state["vecs"] = chunks, vecs
    json.dump({"chunks": chunks, "vecs": vecs.tolist()}, open(INDEX, "w"))
    return {"chunks": len(chunks)}

@app.post("/ask")
def ask(question: str, model: str = "llama3.2:3b", k: int = 4):
    if state["vecs"] is None:
        raise HTTPException(400, "Inget index. Kör POST /index först.")
    q = embed([question])[0]
    v = state["vecs"]
    sims = v @ q / (np.linalg.norm(v, axis=1) * np.linalg.norm(q) + 1e-9)
    top = np.argsort(-sims)[:k]
    ctx = "\n\n".join(f"[{state['chunks'][i]['source']}] {state['chunks'][i]['text']}" for i in top)
    prompt = ("Svara på frågan med endast information från utdragen nedan. "
              "Finns svaret inte där, säg att det inte framgår. Svara på svenska.\n\n"
              f"UTDRAG:\n{ctx}\n\nFRÅGA: {question}")
    r = httpx.post(f"{OLLAMA}/api/generate", timeout=300,
                   json={"model": model, "prompt": prompt, "stream": False})
    r.raise_for_status()
    return {"answer": r.json()["response"],
            "sources": [{"source": state["chunks"][i]["source"], "score": float(sims[i])} for i in top]}
