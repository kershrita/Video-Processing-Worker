# Video Processing Worker

Production-ready video transcoding worker for Azure Container Apps. Converts raw videos to multi-resolution, encrypted HLS/DASH streaming formats.

## System Architecture

![System Architecture Diagram](docs/assets/Video%20Processor%20Worker.png)

The worker integrates into a complete video processing pipeline:
- **CI/CD**: GitHub Actions builds and deploys container images
- **Backend**: Django handles video upload and webhook notifications
- **Storage**: Azure Blob Storage for raw and processed videos
- **Processing**: Container Apps Job processes videos on demand
- **Delivery**: CDN serves HLS/DASH segments to users

## Quick Start

### Installation

```bash
pip install -e .
```

### Configuration

Create `.env` file:

```env
# Azure Storage
AZURE_STORAGE_ACCOUNT=your-storage-account
AZURE_QUEUE_NAME=video-jobs
RAW_CONTAINER=raw-videos
PROCESSED_CONTAINER=processed-videos

# Webhook (optional)
WEBHOOK_URL=https://your-backend.com/api/videos/webhook/
WEBHOOK_SECRET=your-shared-secret
```

### Run

```bash
video-worker
```

### Docker

**Build Docker image:**

```bash
docker build -t video-processor:latest .
```

**Run Docker container:**

```bash
# With local Azurite (development)
docker run -it \
  --env AZURE_STORAGE_CONNECTION_STRING="UseDevelopmentStorage=true" \
  --env AZURE_QUEUE_NAME="video-jobs" \
  --env RAW_CONTAINER="raw-videos" \
  --env PROCESSED_CONTAINER="processed-videos" \
  video-processor:latest

# With real Azure storage (production)
docker run -it \
  --env AZURE_STORAGE_CONNECTION_STRING="$AZURE_STORAGE_CONNECTION_STRING" \
  --env AZURE_CLIENT_ID="$AZURE_CLIENT_ID" \
  --env AZURE_QUEUE_NAME="video-jobs" \
  --env RAW_CONTAINER="raw-videos" \
  --env PROCESSED_CONTAINER="processed-videos" \
  video-processor:latest
```

**Push to Azure Container Registry:**

```bash
# Login to ACR
az acr login --name mentlmsregistry-hmabheeydza2dacg.azurecr.io

# Tag image
docker tag video-processor:latest mentlmsregistry-hmabheeydza2dacg.azurecr.io/video-processor:latest

# Push
docker push mentlmsregistry-hmabheeydza2dacg.azurecr.io/video-processor:latest
```

## Features

- **Adaptive multi-resolution transcoding** - 1080p, 720p, 480p, 360p (no upscaling)
- **AES-128 encrypted segments** - Secure video delivery
- **HLS + DASH dual-format** - Wide client compatibility
- **Azure Managed Identity** - No hardcoded credentials
- **Idempotent processing** - Safe retries via `_SUCCESS` marker
- **Structured JSON logging** - Easy monitoring and debugging
- **Webhook notifications** - Backend integration with HMAC-SHA256 signatures

## Project Structure

```
src/
├── worker.py              # Main orchestration
├── transcoder.py          # FFmpeg video transcoding (adaptive resolution)
├── packager.py            # Shaka Packager CMAF packaging
├── storage_service.py     # Azure Blob Storage operations
├── webhook_client.py      # Backend notifications
├── azure_clients.py       # Azure SDK initialization
├── config.py              # Settings and constants
├── models.py              # Data validation
└── utils.py               # Helper functions
```

## Technology Stack

- Python 3.11+ with type hints
- FFmpeg - Multi-resolution H.264 transcoding
- Shaka Packager - CMAF packaging (HLS + DASH)
- Azure Storage Blob & Queue
- Azure Managed Identity (Credential-less auth)
- Pydantic - Data validation
- structlog - Structured JSON logging
- Docker - Container deployment

## Documentation

- **[Deployment Guide](docs/deployment.md)** - Complete step-by-step Azure setup with ARM template, testing, troubleshooting
- **[Backend Integration](docs/backend-integration.md)** - Django/Flask integration, webhook handling, queue message creation
- **[API Reference](docs/api-reference.md)** - Queue message schema, webhook payload format, output structure
- **[Configuration](docs/configuration.md)** - Environment variables, FFmpeg settings, resource requirements
