FROM python:3.12-slim

WORKDIR /app

COPY apps/claim-extractor/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/claim-extractor /app/apps/claim-extractor

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/claim-extractor/app.py"]
