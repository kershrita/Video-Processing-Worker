# API Reference

## Queue Message Schema

### JobMessage

Messages sent to Azure Storage Queue to trigger video processing jobs.

**Format:** JSON

**Fields:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `jobId` | string | Yes | Unique job identifier. Used for working directory and tracking. Min length: 1 |
| `inputBlob` | string | Yes | Path to input video file in `raw-videos` container. Min length: 1 |
| `outputPrefix` | string | Yes | Output path prefix in `processed-videos` container. Min length: 1 |

**Example:**

```json
{
  "jobId": "a3f8c2e1-9b4d-4f1a-8c3d-7e9f1a2b3c4d",
  "inputBlob": "uploads/2024/01/course-video.mp4",
  "outputPrefix": "processed/courses/123/video-456"
}
```

**Encoding:**

Messages can be sent as:
- Plain JSON string
- Base64-encoded JSON (automatically decoded by worker)

---

## Webhook Payload Schema

### WebhookPayload

Notifications sent from worker to backend after job completion or failure.

**Format:** JSON

**Headers:**

| Header | Description |
|--------|-------------|
| `Content-Type` | `application/json` |
| `X-Webhook-Signature` | HMAC-SHA256 signature (if webhook secret configured) |
| `X-Job-Id` | Job identifier for quick routing |

**Common Fields:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `job_id` | string | Yes | Job identifier from queue message |
| `status` | string | Yes | `"downloading"`, `"transcoding"`, `"packaging"`, `"uploading"`, `"completed"`, or `"failed"` |
| `timestamp` | string | Yes | ISO 8601 timestamp (UTC) |
| `progress` | integer | No | Progress percentage (0-100) |
| `message` | string | No | Human-readable progress message |

**Progress Webhooks (status: "downloading", "transcoding", "packaging", "uploading"):**

| Status | Progress | Description |
|--------|----------|-------------|
| `downloading` | 5% | Downloading video from storage |
| `transcoding` | 20% | Transcoding to multiple resolutions |
| `packaging` | 70% | Packaging as encrypted HLS/DASH |
| `uploading` | 90% | Uploading processed files |
| `completed` | 100% | Processing complete |

**Example Progress:**

```json
{
  "job_id": "a3f8c2e1-9b4d-4f1a-8c3d-7e9f1a2b3c4d",
  "status": "transcoding",
  "timestamp": "2026-01-07T14:30:00Z",
  "progress": 20,
  "message": "Transcoding video to multiple resolutions"
}
```

**Success Payload (`status: "completed"`):**

| Field | Type | Description |
|-------|------|-------------|
| `progress` | integer | Always `100` |
| `message` | string | Success message |
| `output_path` | string | Base path to processed outputs |
| `hls_manifest` | string | Path to HLS master playlist (`.m3u8`) |
| `dash_manifest` | string | Path to DASH manifest (`.mpd`) |
| `encryption_key` | string | Path to encryption key file |

**Example Success:**

```json
{
  "job_id": "a3f8c2e1-9b4d-4f1a-8c3d-7e9f1a2b3c4d",
  "status": "completed",
  "timestamp": "2026-01-07T14:32:15Z",
  "progress": 100,
  "message": "Video processing completed successfully",
  "output_path": "video-456",
  "hls_manifest": "video-456/master.m3u8",
  "dash_manifest": "video-456/manifest.mpd",
  "encryption_key": "video-456/encryption.key"
}
```

**Failure Payload (`status: "failed"`):**

| Field | Type | Description |
|-------|------|-------------|
| `error_message` | string | Error description |

**Example Failure:**

```json
{
  "job_id": "a3f8c2e1-9b4d-4f1a-8c3d-7e9f1a2b3c4d",
  "status": "failed",
  "timestamp": "2026-01-07T14:32:15Z",
  "error_message": "Failed to download raw-videos/uploads/2024/01/course-video.mp4: BlobNotFound"
}
```

---

## Webhook Signature Verification

### Python (Django)

```python
import hmac
import hashlib
import json

def verify_webhook_signature(request, secret):
    """Verify HMAC signature from webhook."""
    signature = request.headers.get('X-Webhook-Signature', '')
    payload = request.body.decode('utf-8')
    
    expected_signature = hmac.new(
        secret.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(signature, expected_signature)
```

### Node.js (Express)

```javascript
const crypto = require('crypto');

function verifyWebhookSignature(req, secret) {
  const signature = req.headers['x-webhook-signature'] || '';
  const payload = JSON.stringify(req.body);
  
  const expectedSignature = crypto
    .createHmac('sha256', secret)
    .update(payload)
    .digest('hex');
  
  return crypto.timingSafeEqual(
    Buffer.from(signature),
    Buffer.from(expectedSignature)
  );
}
```

---

## Output File Structure

### CMAF Directory Layout

```
{outputPrefix}/cmaf/
├── master.m3u8                    # HLS master playlist
├── manifest.mpd                   # DASH manifest
├── encryption.key                 # AES-128 encryption key (16 bytes)
│
├── video_1080/                    # 1920x1080, 5000k bitrate
│   ├── init.mp4                  # Initialization segment
│   ├── 1.m4s                     # Segment 1 (4 seconds)
│   ├── 2.m4s                     # Segment 2 (4 seconds)
│   ├── ...
│   ├── playlist.m3u8             # HLS media playlist
│   └── iframe.m3u8               # HLS I-frame playlist
│
├── video_720/                     # 1280x720, 2800k bitrate
│   └── (same structure)
│
├── video_480/                     # 854x480, 1400k bitrate
│   └── (same structure)
│
├── video_360/                     # 640x360, 800k bitrate
│   └── (same structure)
│
├── audio/                         # AAC 128k, 48kHz, stereo
│   ├── init.mp4
│   ├── 1.m4s
│   ├── ...
│   └── playlist.m3u8
│
└── _SUCCESS                       # Empty file marking completion
```

### File Types

**Manifests:**
- `.m3u8` - HLS playlists (text)
- `.mpd` - DASH manifest (XML)

**Media Files:**
- `init.mp4` - CMAF initialization segment (no media data)
- `*.m4s` - CMAF media segments (encrypted video/audio)

**Metadata:**
- `encryption.key` - Raw AES-128 key (16 bytes binary)
- `_SUCCESS` - Empty completion marker

---

## Video Resolutions

| Name | Resolution | Bitrate | Profile | Use Case |
|------|-----------|---------|---------|----------|
| 1080p | 1920x1080 | 5000k | High | Full HD displays, good connections |
| 720p | 1280x720 | 2800k | High | HD displays, moderate connections |
| 480p | 854x480 | 1400k | Main | SD displays, mobile devices |
| 360p | 640x360 | 800k | Main | Low bandwidth, mobile networks |

**Audio:** Single shared stream across all resolutions
- Codec: AAC-LC
- Bitrate: 128 kbps
- Sample Rate: 48 kHz
- Channels: Stereo

**GOP Structure:**
- Keyframe interval: 2 seconds
- GOP size: 48 frames (for 24fps content)
- Scene cut detection: Disabled (consistent GOP structure)

**Segment Duration:**
- Fragment duration: 2 seconds (FFmpeg)
- Segment duration: 4 seconds (Shaka Packager)
- CMAF-compatible for both HLS and DASH

---

## Error Codes

### Queue Message Errors

| Error | Cause | Resolution |
|-------|-------|------------|
| `Invalid job message: JSON decode error` | Malformed JSON | Check message format |
| `Invalid job message: Field required` | Missing required field | Include jobId, inputBlob, outputPrefix |
| `Invalid job message: String should have at least 1 character` | Empty field value | Provide non-empty values |

### Processing Errors

| Error | Cause | Resolution |
|-------|-------|------------|
| `Failed to download {blob}: BlobNotFound` | Input blob doesn't exist | Verify blob was uploaded |
| `FFmpeg video transcode failed for {resolution}` | Invalid video format | Check FFmpeg supports the codec |
| `FFmpeg audio transcode failed` | No audio stream | Use video with audio or modify worker |
| `Shaka Packager failed` | Invalid fragmented MP4 | Check FFmpeg output format |
| `Failed to upload {file}` | Network or permissions issue | Check managed identity permissions |

### Webhook Errors

| Log Message | Cause | Resolution |
|------------|-------|------------|
| `webhook_timeout` | Backend not responding | Check backend URL and firewall |
| `webhook_failed` | Non-2xx response code | Check backend webhook endpoint |
| `webhook_error` | Network error | Verify connectivity to backend |

---

## Idempotency

The worker is idempotent - reprocessing the same job will:
1. Check for `{outputPrefix}/_SUCCESS` marker
2. If exists, skip processing
3. Send success webhook with existing output path
4. Delete queue message

This prevents duplicate processing if:
- Queue message is delivered twice
- Job is manually resubmitted
- Container App job retries after timeout
