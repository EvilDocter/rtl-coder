FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    OLLAMA_MODELS=/tmp/ollama_models

RUN apt-get update && apt-get install -y --no-install-recommends \
    verilator \
    yosys \
    iverilog \
    curl \
    ca-certificates \
    zstd \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN tr -d '\r' < /app/start.sh > /tmp/start.sh && mv /tmp/start.sh /app/start.sh && chmod +x /app/start.sh

EXPOSE 7860

CMD ["/app/start.sh"]
