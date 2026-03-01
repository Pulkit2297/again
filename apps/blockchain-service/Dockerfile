FROM python:3.12-slim

WORKDIR /app

COPY apps/blockchain-service/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/blockchain-service /app/apps/blockchain-service

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/blockchain-service/app.py"]
