# Image for the API and the consumer (docker-compose.yml runs both from it; the consumer only changes the command).
FROM python:3.12-slim
WORKDIR /app

# Install packages first, so editing code does not reinstall them.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 -r requirements.txt

COPY app ./app

# 0.0.0.0 = listen inside the container; compose publishes it on 127.0.0.1:8000 only.
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]