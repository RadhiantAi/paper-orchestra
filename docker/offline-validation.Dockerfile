# Linux amd64 Python 3.14.10, resolved 4 December 2026.
FROM python:3.14-slim@sha256:080b4f1282edb604b21e61dfca35d1d215ed6cd1c17de27ccfc34e6fadc4ee49
# A dated archive fixes the dependency set; signature verification remains enabled.
RUN rm /etc/apt/sources.list.d/debian.sources && \
    printf '%s\n' \
      'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/20261204T000000Z/ trixie main' \
      'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian-security/20261204T000000Z/ trixie-security main' \
      > /etc/apt/sources.list.d/validation.list && \
    apt-get update && apt-get install -y --no-install-recommends \
      tesseract-ocr libreoffice-writer libreoffice-math libgl1 fonts-dejavu-core && \
    rm -rf /var/lib/apt/lists/*
COPY requirements-lock.txt /opt/validation/requirements-lock.txt
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps \
      -r /opt/validation/requirements-lock.txt && python -m pip check
COPY validation_entrypoint.py /opt/validation/validation_entrypoint.py
ENV PAPER_NETWORK_MODE=offline PYTHONDONTWRITEBYTECODE=1 HOME=/tmp \
    MPLCONFIGDIR=/tmp/matplotlib HYPOTHESIS_STORAGE_DIRECTORY=/tmp/hypothesis \
    RUN_OCR_INTEGRATION=1 RUN_OFFICE_INTEGRATION=1 OFFICE_TEST_ENGINE=libreoffice
WORKDIR /workspace
USER 65534:65534
ENTRYPOINT ["python", "/opt/validation/validation_entrypoint.py"]
