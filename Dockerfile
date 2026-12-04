# PackCheck: one container serves both the website and the API.
# Build:  docker build -t packcheck .      Run:  docker run --env-file .env -p 8000:8000 packcheck
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    FLAGS_use_mkldnn=0

# System libraries OpenCV and PaddlePaddle need at run time
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 libgl1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch first (for EasyOCR): the default PyTorch wheel bundles GPU libraries and is several GB bigger
COPY requirements.txt .
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

COPY . .

# Download the OCR models into the image now, so the first scan after a cold start doesn't download them.
# Never fails the build: if a download fails here, that model is fetched on first use instead.
RUN python scripts/warm_models.py

EXPOSE 8000
# --proxy-headers: the cloud host terminates HTTPS in front of the app
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
