import os, boto3, httpx
from fastapi import FastAPI

app = FastAPI(title="ai-platform-api")
S3 = os.environ["S3_ENDPOINT"]
OLLAMA = os.environ["OLLAMA_URL"]

def s3():
    return boto3.client("s3", endpoint_url=S3,
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"])

@app.get("/health")
def health():
    return {"status": "ok"}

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
