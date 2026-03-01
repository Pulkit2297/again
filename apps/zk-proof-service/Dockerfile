FROM python:3.12-slim

WORKDIR /app

COPY apps/zk-proof-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/zk-proof-service /app/apps/zk-proof-service

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/zk-proof-service/app.py"]
