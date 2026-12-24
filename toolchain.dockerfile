FROM docker.io/python:3.11.11-slim-bookworm@sha256:081075da77b2b55c23c088251026fb69a7b2bf92471e491ff5fd75c192fd38e5
WORKDIR /home/nonroot

RUN apt-get update && apt-get install -y \
    wget coreutils libgoogle-perftools-dev \
    && rm -rf /var/lib/apt/lists/*
RUN command -v wget

ENV LC_ALL=C \
    PYTHONUNBUFFERED=1 \
    LD_PRELOAD=libtcmalloc_minimal.so \
    UV_SYSTEM_PYTHON=true

RUN pip install uv==0.1.31
RUN uv pip install virtualenv==20.25.0 wheel==0.42.0
