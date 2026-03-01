FROM python:3.12-slim

WORKDIR /app

COPY apps/api-gateway/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/api-gateway /app/apps/api-gateway

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/api-gateway/app.py"]
