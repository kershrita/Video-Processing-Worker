FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    wget \
    unzip \
    ffmpeg \
    curl \
    ca-certificates \
    gnupg \
    lsb-release \
    && rm -rf /var/lib/apt/lists/*

# Install Azure CLI
RUN curl -sL https://aka.ms/InstallAzureCLIDeb | bash

# Install Shaka Packager
RUN wget https://github.com/shaka-project/shaka-packager/releases/download/v3.2.0/packager-linux-x64 -O /usr/local/bin/packager \
    && chmod +x /usr/local/bin/packager

# Set working directory
WORKDIR /app

# Copy project files
COPY pyproject.toml .
COPY src/*.py src/

# Install Python package
RUN pip install --no-cache-dir -e .

# Create working directory for video processing
RUN mkdir -p /tmp/work /root/.azure

# Run the worker
CMD ["python", "-m", "worker"]
