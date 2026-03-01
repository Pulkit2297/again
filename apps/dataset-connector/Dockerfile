FROM python:3.12-slim

WORKDIR /app

COPY apps/dataset-connector/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/dataset-connector /app/apps/dataset-connector

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/dataset-connector/app.py"]
