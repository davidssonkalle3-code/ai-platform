import os, boto3
c = boto3.client("s3", endpoint_url=os.environ["S3_ENDPOINT"],
    aws_access_key_id=os.environ["MINIO_ROOT_USER"],
    aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"])
bucket = os.environ.get("BUCKET", "datasets")
n = 0
for o in c.list_objects_v2(Bucket=bucket).get("Contents", []):
    dest = os.path.join("/data", o["Key"])
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    c.download_file(bucket, o["Key"], dest)
    print("hämtade", o["Key"]); n += 1
print(f"klart: {n} filer")
