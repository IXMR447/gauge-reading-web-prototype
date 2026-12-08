FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    GAUGE_DATA_DIR=/var/lib/gauge \
    PORT=8765

WORKDIR /app

ARG INCLUDE_MODELS=false
# Headless JSON/geometry mode uses wheels and needs no OS graphics packages.
RUN if [ "$INCLUDE_MODELS" = "true" ]; then \
      sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources \
      && apt-get update -o Acquire::Retries=3 \
      && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
      && rm -rf /var/lib/apt/lists/*; \
    fi
COPY requirements-cloud.txt requirements-cloud-model.txt ./
RUN python -m pip install --no-cache-dir -r requirements-cloud.txt \
    && if [ "$INCLUDE_MODELS" = "true" ]; then \
         python -m pip install --no-cache-dir -r requirements-cloud-model.txt; \
       fi

COPY . .

RUN mkdir -p /var/lib/gauge

EXPOSE 8765

CMD ["sh", "-c", "exec python app.py --host 0.0.0.0 --port ${PORT:-8765}"]
