# Configuration Reference

## Environment Variables

### Required Settings

| Variable | Description | Example |
|----------|-------------|---------|
| `AZURE_QUEUE_NAME` | Azure Storage Queue name for job messages | `video-jobs` |
| `RAW_CONTAINER` | Blob container for raw input videos | `raw-videos` |
| `PROCESSED_CONTAINER` | Blob container for processed outputs | `processed-videos` |

### Azure Authentication

**Option 1: Managed Identity (Production)**

| Variable | Description | Required |
|----------|-------------|----------|
| `AZURE_STORAGE_ACCOUNT` | Storage account name | Yes |
| `AZURE_CLIENT_ID` | User-assigned managed identity client ID | No (uses system-assigned if omitted) |

**Option 2: Connection String (Local Development)**

| Variable | Description | Required |
|----------|-------------|----------|
| `AZURE_STORAGE_CONNECTION_STRING` | Full connection string with account key | Yes (if not using managed identity) |

### Optional Settings

| Variable | Description | Default |
|----------|-------------|---------|
| `WEBHOOK_URL` | Backend URL for job status notifications | `""` (disabled) |
| `WEBHOOK_SECRET` | Shared secret for HMAC-SHA256 signatures | `""` (no signature) |

---

## Video Encoding Configuration

### Resolution Settings

Located in `src/config.py`:

```python
VIDEO_RESOLUTIONS = {
    "1080": VideoResolution(width=1920, height=1080, bitrate="5000k"),
    "720": VideoResolution(width=1280, height=720, bitrate="2800k"),
    "480": VideoResolution(width=854, height=480, bitrate="1400k"),
    "360": VideoResolution(width=640, height=360, bitrate="800k"),
}
```

**Customization:** Edit the dictionary to add/remove resolutions or adjust bitrates.

### Audio Settings

```python
AUDIO_BITRATE = "128k"              # AAC bitrate
AUDIO_SAMPLE_RATE = "48000"         # Sample rate in Hz
AUDIO_CHANNELS = "2"                # Stereo
```

### GOP (Group of Pictures)

```python
GOP_DURATION_SECONDS = 2            # Keyframe every 2 seconds
GOP_SIZE_24FPS = 48                 # For 24fps video (2s * 24fps)
```

**Note:** Fixed GOP size works for most content. For variable framerates, consider dynamic GOP calculation.

### Fragment & Segment Duration

```python
FRAGMENT_DURATION_MICROSECONDS = 2000000   # FFmpeg fragments (2 seconds)
SEGMENT_DURATION_SECONDS = 4               # Shaka Packager segments
FRAGMENT_DURATION_SECONDS = 4              # Shaka Packager fragments
```

**Recommendation:** Keep segment duration at 4 seconds for optimal HLS/DASH compatibility.

---

## Timeout Settings

All timeouts in seconds:

| Constant | Default | Description |
|----------|---------|-------------|
| `VIDEO_TRANSCODE_TIMEOUT` | 7200 | FFmpeg video transcoding (2 hours) |
| `AUDIO_TRANSCODE_TIMEOUT` | 3600 | FFmpeg audio transcoding (1 hour) |
| `PACKAGING_TIMEOUT` | 3600 | Shaka Packager execution (1 hour) |
| `WEBHOOK_TIMEOUT` | 30 | Webhook HTTP request timeout |
| `QUEUE_VISIBILITY_TIMEOUT` | 3600 | Queue message visibility (1 hour) |

**Adjustment:** Increase timeouts for very long videos (e.g., 3+ hours).

---

## Encryption Settings

```python
ENCRYPTION_KEY_SIZE_BYTES = 16      # AES-128 (16 bytes = 128 bits)
PROTECTION_SCHEME = "cbcs"          # CMAF-compatible encryption
```

**Supported Schemes:**
- `cbcs` - Cipher Block Chaining with Sub-sample patterns (recommended for CMAF)
- `cenc` - Common Encryption (alternative, less compatible)

---

## Working Directory

```python
WORK_DIR_BASE = "/tmp/work"
```

**Container Apps:** Temporary storage is limited. Ensure sufficient disk space for:
- Input video
- Transcoded videos (4 resolutions + audio)
- CMAF packaged segments

**Estimate:** ~3x input file size minimum.

---

## Logging Configuration

Structured JSON logging is configured in `src/utils.py`:

```python
structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.processors.JSONRenderer()
    ]
)
```

**Log Levels:**
- `info` - Normal operations
- `error` - Failures requiring attention
- `warning` - Non-critical issues
- `debug` - Detailed diagnostic info (enable for troubleshooting)

**Log Events:**
- `job_started`
- `downloading_input`
- `transcoding_video`
- `transcoding_audio`
- `packaging_cmaf`
- `uploading_outputs`
- `webhook_sent`
- `job_completed`
- `job_failed`

---

## Container Apps Job Configuration

### Resource Limits

```yaml
resources:
  cpu: 2          # vCPU cores
  memory: 4Gi     # Memory allocation
```

**Recommendations:**
- Minimum: 2 vCPU, 4 GiB RAM
- Optimal: 4 vCPU, 8 GiB RAM (2x faster transcoding)

### Replica Settings

```yaml
replicaTimeout: 7200              # 2 hours max execution
replicaRetryLimit: 1              # Retry once on failure
parallelism: 1                    # Process one job at a time
```

**Scale Rule:**

```yaml
scale:
  minExecutions: 0
  maxExecutions: 10
  rules:
    - name: queue-scaling
      azureQueue:
        queueLength: 1            # Trigger when ≥1 message in queue
```

---

## Example .env File

```env
# Required
AZURE_QUEUE_NAME=video-jobs
RAW_CONTAINER=raw-videos
PROCESSED_CONTAINER=processed-videos

# Production (Managed Identity)
AZURE_STORAGE_ACCOUNT=mentlmsstorage
AZURE_CLIENT_ID=a3f8c2e1-9b4d-4f1a-8c3d-7e9f1a2b3c4d

# OR Local Development (Connection String)
AZURE_STORAGE_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=mentlmsstorage;AccountKey=...;EndpointSuffix=core.windows.net

# Optional
WEBHOOK_URL=https://api.mentlms.com/api/videos/webhook/
WEBHOOK_SECRET=your-secure-random-secret-here
```

---

## Configuration Validation

The worker validates configuration on startup:

```python
settings = Settings()
settings.validate_required_settings()
```

**Validation Checks:**
- Required environment variables present
- Queue name not empty
- Container names not empty

**Failure:** Raises `ValueError` with list of missing variables.

---

## Advanced Configuration

### Custom Video Resolutions

To add a 4K resolution:

```python
# In src/config.py
VIDEO_RESOLUTIONS = {
    "2160": VideoResolution(width=3840, height=2160, bitrate="12000k"),
    "1080": VideoResolution(width=1920, height=1080, bitrate="5000k"),
    # ... rest of resolutions
}
```

### Multiple Audio Tracks

Currently not supported. To add multi-language audio:

1. Modify `Transcoder._transcode_audio()` to transcode multiple audio streams
2. Update `Packager._build_packager_command()` to include all audio streams
3. Set unique `hls_group_id` for each language

### GPU Acceleration

To use NVIDIA GPU for faster transcoding:

1. Change `-c:v libx264` to `-c:v h264_nvenc` in `transcoder.py`
2. Add GPU resource to Container Apps Job configuration
3. Use GPU-enabled base image in Dockerfile

**Note:** Increases cost but reduces processing time by 3-5x.
