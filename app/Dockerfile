FROM python:3.12-slim
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" boto3 httpx pypdf numpy
WORKDIR /app
COPY main.py pipeline.py .
USER 10001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
