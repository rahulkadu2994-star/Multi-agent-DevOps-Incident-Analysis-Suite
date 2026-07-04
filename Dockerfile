FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBWRITE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    langchain-openai==0.2.14 \
    langchain-google-vertexai==2.0.11 \
    google-cloud-storage==2.19.0

COPY app/ ./app/
COPY static/ ./static/
COPY sample_logs/ ./sample_logs/

RUN mkdir -p uploads

EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
