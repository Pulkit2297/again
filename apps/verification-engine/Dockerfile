FROM python:3.12-slim

WORKDIR /app

COPY apps/verification-engine/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY common_py /app/common_py
COPY apps/verification-engine /app/apps/verification-engine

ENV PYTHONPATH=/app
CMD ["python", "/app/apps/verification-engine/app.py"]
