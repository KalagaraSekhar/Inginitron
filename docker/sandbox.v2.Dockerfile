FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Git is required by repository intelligence tests.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace

COPY requirements.txt /tmp/requirements.txt

# Install CFFI independently, then resolve the remaining dependencies.
RUN python -m pip install --no-cache-dir cffi==2.1.1

RUN python -m pip install --no-cache-dir \
    -r /tmp/requirements.txt \
    pytest-asyncio==1.5.0

# Allow Git operations in the mounted project workspace.
RUN git config --system --add safe.directory /workspace

WORKDIR /workspace
