FROM python:3.12-slim
WORKDIR /app

# matplotlib is only needed for --plot on your own machine, so the container skips it.
RUN pip install --no-cache-dir --default-timeout=120 --retries 10 "requests>=2.31" "confluent-kafka>=2.5"

COPY generate_data.py inject.py ./

CMD ["python", "generate_data.py", "--bootstrap", "kafka:19092", "--api-url", "http://api:8000"]