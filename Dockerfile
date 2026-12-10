# Acompaña en un contenedor Linux local.
#
# La inferencia sigue siendo local: el navegador captura cámara y micrófono y
# envía los datos a este contenedor, que corre en la misma máquina. No se usa
# nube, CDN ni servicios externos en tiempo de ejecución.

FROM python:3.11-slim-bookworm AS llama-builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git cmake build-essential ca-certificates \
        libssl-dev zlib1g-dev libzstd-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
COPY scripts/build_llama.sh scripts/build_llama.sh
RUN sed -i 's/\r$//' scripts/build_llama.sh \
    && bash scripts/build_llama.sh


FROM python:3.11-slim-bookworm

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ACOMPANA_HOST=0.0.0.0 \
    ACOMPANA_PORT=8010

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg tesseract-ocr \
        libsndfile1 libgomp1 libstdc++6 libssl3 zlib1g libzstd1 libglib2.0-0 \
        espeak-ng-data libespeak-ng1 \
        curl unzip bzip2 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

COPY app ./app
COPY src ./src
COPY scripts ./scripts
COPY assets ./assets
COPY tests ./tests
COPY Makefile pytest.ini ./
COPY training/detector/artifacts/billetes_detector.onnx \
     ./training/detector/artifacts/billetes_detector.onnx
COPY training/classifier/artifacts/billetes_classifier.onnx \
     ./training/classifier/artifacts/billetes_classifier.onnx

COPY --from=llama-builder /src/vendor/llama.cpp/build/bin \
     ./vendor/llama.cpp/build/bin

RUN sed -i 's/\r$//' scripts/*.sh

ARG ACOMPANA_VOSK_LARGE=0
RUN ACOMPANA_VOSK_LARGE=${ACOMPANA_VOSK_LARGE} bash scripts/download_models.sh

RUN useradd -m -u 1000 acompania \
    && mkdir -p /app/data /app/logs \
    && chown -R acompania:acompania /app

USER acompania

EXPOSE 8010
VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8010/api/health || exit 1

CMD ["bash", "scripts/run_mvp.sh"]
