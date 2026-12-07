FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8765

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libgl1 \
        libglib2.0-0 \
        libsm6 \
        libxext6 \
        libxrender1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-cloud.txt .
RUN python -m pip install --no-cache-dir -r requirements-cloud.txt

COPY . .

EXPOSE 8765

CMD ["sh", "-c", "python app.py --host 0.0.0.0 --port ${PORT:-8765}"]
