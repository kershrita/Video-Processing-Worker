# Backend Integration Guide
## Django Backend - Video Processing Worker

This guide covers the complete integration between your Django backend and the Azure-based video processing microservice.

---

## Table of Contents

1. [Workflow Overview](#workflow-overview)
2. [Architecture Diagram](#architecture-diagram)
3. [Prerequisites](#prerequisites)
4. [Azure Setup](#azure-setup)
5. [Django Backend Implementation](#django-backend-implementation)
6. [Admin Workflow: Video Upload](#admin-workflow-video-upload)
7. [User Workflow: Video Playback](#user-workflow-video-playback)
8. [Webhook Notifications](#webhook-notifications)
9. [Video Player Integration](#video-player-integration)
10. [Security & Best Practices](#security--best-practices)
11. [Error Handling](#error-handling)
12. [Monitoring & Debugging](#monitoring--debugging)

---

## Workflow Overview

### 👨‍💼 Admin Workflow (Video Upload & Processing)

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Admin      │───▶│   Frontend   │───▶│   Django     │───▶│  Azure Blob  │───▶│   Azure      │
│   Uploads    │    │   (Upload    │    │   Backend    │    │  Storage     │    │   Queue      │
│   Video      │    │    Form)     │    │              │    │ (raw-videos) │    │ (video-jobs) │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
                                                                                        │
                                                                                        ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Frontend   │◀───│   Django     │◀───│   Webhook    │◀───│   Video      │◀───│  Container   │
│   Shows      │    │   Backend    │    │   Callback   │    │  Processor   │    │  App Job     │
│   Result     │    │  (Updates DB)│    │  (Success/   │    │  Worker      │    │  Triggered   │
│              │    │              │    │   Error)     │    │              │    │              │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

**Step-by-Step:**

1. **Admin** opens the video upload page on the frontend
2. **Frontend** sends video file to Django backend API
3. **Backend** uploads raw video to Azure Blob Storage (`raw-videos` container)
4. **Backend** sends a queue message to `video-jobs` queue
5. **Queue** triggers the Azure Container Apps Job
6. **Worker** downloads video, transcodes to multi-resolution, packages as encrypted HLS/DASH
7. **Worker** uploads processed files to `processed-videos` container
8. **Worker** sends webhook to backend (success with output path OR error with message)
9. **Backend** updates database and notifies frontend
10. **Frontend** shows success/error message to admin

---

### 👤 User Workflow (Video Playback)

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Authorized  │───▶│   Frontend   │───▶│   Django     │───▶│  Generate    │───▶│   Return     │
│    User      │    │  (Requests   │    │   Backend    │    │  SAS Token   │    │  Signed URLs │
│  Opens Video │    │   Playback)  │    │ (Auth Check) │    │              │    │              │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
                                                                                        │
                                                                                        ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐                                │
│    User      │◀───│  HLS.js/     │◀───│  Azure Front │◀───────────────────────────────┘
│   Watches    │    │  Video.js    │    │  Door CDN    │
│   Video      │    │  Player      │    │              │
└──────────────┘    └──────────────┘    └──────────────┘
```

**Step-by-Step:**

1. **Authorized user** clicks to play a video on the frontend
2. **Frontend** requests playback info from Django backend API
3. **Backend** verifies user authorization (enrollment, subscription, etc.)
4. **Backend** generates time-limited SAS tokens for video assets
5. **Backend** returns signed URLs (HLS playlist, encryption key)
6. **Frontend** initializes video player with the signed HLS URL
7. **Player** streams video segments via Azure Front Door CDN
8. **CDN** serves encrypted video segments with low latency

---

## Architecture Diagram

```
                                    ADMIN WORKFLOW
                                    ══════════════
┌─────────────────┐                                          
│   Admin         │                                          
│   Frontend      │─────────────────────┐                    
└─────────────────┘                     │                    
                                        ▼                    
                               ┌─────────────────┐      ┌──────────────────┐
                               │  Django Backend │─────▶│  Azure Storage   │
                               │                 │      │  Queue           │
                               │  • Upload API   │      │  (video-jobs)    │
                               │  • Webhook API  │      └──────────────────┘
                               │  • Playback API │               │
                               └─────────────────┘               │
                                        │                        ▼
                                        │              ┌─────────────────────┐
                                        │              │  Video Processor    │
                                        │              │  (Container App Job)│
                                        │              │                     │
                                        │              │  • FFmpeg transcode │
                                        │              │  • Shaka packaging  │
                                        │              │  • AES encryption   │
                                        │              │  • Webhook callback │
                                        │              └─────────────────────┘
                                        │                        │
                               ┌────────┴────────┐               │
                               │  Azure Blob     │◀──────────────┘
                               │  Storage        │  (processed videos)
                               │  ─────────────  │
                               │  raw-videos     │
                               │  processed-vids │
                               └─────────────────┘
                                        │
                                    USER WORKFLOW
                                    ═════════════
                                        │
                                        ▼
                               ┌─────────────────┐
                               │  Azure Front    │
                               │  Door CDN       │
                               └─────────────────┘
                                        │
                                        ▼
                               ┌─────────────────┐
                               │  User           │
                               │  Video Player   │
                               │  (HLS.js)       │
                               └─────────────────┘
```

---

## Prerequisites

### Required Azure Resources

- Azure Storage Account: `mentlmsstorage`
- Storage Containers: `raw-videos`, `processed-videos`
- Storage Queue: `video-jobs`
- Azure Container Apps Job: `video-processor-job`
- Azure Front Door CDN: `lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net`

### Python Dependencies

Add to your Django project's `requirements.txt`:

```txt
azure-storage-blob>=12.19.0
azure-storage-queue>=12.9.0
azure-identity>=1.15.0
cryptography>=41.0.0  # For SAS token generation
```

Install:
```bash
pip install azure-storage-blob azure-storage-queue azure-identity cryptography
```

---

## Azure Setup

### 1. Environment Variables

Add to your Django settings or `.env` file:

```python
# settings.py or .env
AZURE_STORAGE_ACCOUNT_NAME = "mentlmsstorage"
AZURE_STORAGE_ACCOUNT_URL = "https://mentlmsstorage.blob.core.windows.net"
AZURE_QUEUE_NAME = "video-jobs"
RAW_VIDEOS_CONTAINER = "raw-videos"
PROCESSED_VIDEOS_CONTAINER = "processed-videos"
AZURE_CDN_ENDPOINT = "https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net"

# Authentication (choose one):
# Option 1: Connection String (Development)
AZURE_STORAGE_CONNECTION_STRING = "DefaultEndpointsProtocol=https;AccountName=..."

# Option 2: Account Key (Production - for SAS generation)
AZURE_STORAGE_ACCOUNT_KEY = "your-account-key-here"

# Option 3: Managed Identity (Most Secure - Azure-hosted backends)
# No credentials needed - uses Azure Managed Identity
```

### 2. Create Azure Storage Client

Create `yourapp/azure_storage.py`:

```python
from django.conf import settings
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions
from azure.storage.queue import QueueServiceClient
from azure.identity import DefaultAzureCredential
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class AzureStorageService:
    """Service for interacting with Azure Storage (Blob + Queue)."""
    
    def __init__(self):
        # Initialize Blob Service Client
        if hasattr(settings, 'AZURE_STORAGE_CONNECTION_STRING'):
            self.blob_service = BlobServiceClient.from_connection_string(
                settings.AZURE_STORAGE_CONNECTION_STRING
            )
            self.queue_service = QueueServiceClient.from_connection_string(
                settings.AZURE_STORAGE_CONNECTION_STRING
            )
        else:
            # Use Managed Identity or Azure CLI credential
            credential = DefaultAzureCredential()
            self.blob_service = BlobServiceClient(
                account_url=settings.AZURE_STORAGE_ACCOUNT_URL,
                credential=credential
            )
            self.queue_service = QueueServiceClient(
                account_url=f"https://{settings.AZURE_STORAGE_ACCOUNT_NAME}.queue.core.windows.net",
                credential=credential
            )
        
        self.raw_container = self.blob_service.get_container_client(
            settings.RAW_VIDEOS_CONTAINER
        )
        self.processed_container = self.blob_service.get_container_client(
            settings.PROCESSED_VIDEOS_CONTAINER
        )
        self.queue = self.queue_service.get_queue_client(settings.AZURE_QUEUE_NAME)
        
        logger.info("Azure Storage Service initialized")
    
    def generate_sas_token(self, blob_name, container_name, expiry_hours=24):
        """
        Generate SAS token for secure blob access.
        
        Args:
            blob_name: Name of the blob (file path in container)
            container_name: Container name (e.g., 'processed-videos')
            expiry_hours: Token validity period in hours
            
        Returns:
            SAS token string
        """
        if not hasattr(settings, 'AZURE_STORAGE_ACCOUNT_KEY'):
            raise ValueError("AZURE_STORAGE_ACCOUNT_KEY required for SAS generation")
        
        sas_token = generate_blob_sas(
            account_name=settings.AZURE_STORAGE_ACCOUNT_NAME,
            container_name=container_name,
            blob_name=blob_name,
            account_key=settings.AZURE_STORAGE_ACCOUNT_KEY,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.utcnow() + timedelta(hours=expiry_hours)
        )
        
        return sas_token
    
    def get_blob_url_with_sas(self, blob_name, container_name, use_cdn=True, expiry_hours=24):
        """
        Get full blob URL with SAS token.
        
        Args:
            blob_name: Blob path in container
            container_name: Container name
            use_cdn: Use Azure Front Door CDN endpoint (recommended)
            expiry_hours: SAS token validity period
            
        Returns:
            Full URL with SAS token
        """
        sas_token = self.generate_sas_token(blob_name, container_name, expiry_hours)
        
        if use_cdn:
            # Use CDN endpoint for better performance
            base_url = settings.AZURE_CDN_ENDPOINT
        else:
            # Direct blob storage endpoint
            base_url = settings.AZURE_STORAGE_ACCOUNT_URL
        
        return f"{base_url}/{container_name}/{blob_name}?{sas_token}"


# Singleton instance
azure_storage = AzureStorageService()
```

---

## Django Backend Implementation

### 1. Database Models

Create `yourapp/models.py`:

```python
from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class VideoProcessingJob(models.Model):
    """Track video processing jobs."""
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('queued', 'Queued'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    # Job identification
    job_id = models.CharField(max_length=255, unique=True, db_index=True)
    
    # User & content metadata
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='video_jobs')
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    
    # Storage paths
    raw_video_path = models.CharField(max_length=500)  # Path in raw-videos container
    output_prefix = models.CharField(max_length=500)   # Path prefix in processed-videos
    
    # Status tracking
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    error_message = models.TextField(blank=True, null=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    queued_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    # Video metadata (populated after processing)
    duration_seconds = models.IntegerField(null=True, blank=True)
    file_size_bytes = models.BigIntegerField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['user', '-created_at']),
        ]
    
    def __str__(self):
        return f"{self.job_id} - {self.title} ({self.status})"
    
    @property
    def master_playlist_url(self):
        """Get CDN URL for HLS master playlist."""
        if self.status != 'completed':
            return None
        
        from .azure_storage import azure_storage
        
        blob_path = f"{self.output_prefix}/cmaf/master.m3u8"
        return azure_storage.get_blob_url_with_sas(
            blob_name=blob_path,
            container_name='processed-videos',
            use_cdn=True,
            expiry_hours=24
        )
    
    @property
    def dash_manifest_url(self):
        """Get CDN URL for DASH manifest."""
        if self.status != 'completed':
            return None
        
        from .azure_storage import azure_storage
        
        blob_path = f"{self.output_prefix}/cmaf/manifest.mpd"
        return azure_storage.get_blob_url_with_sas(
            blob_name=blob_path,
            container_name='processed-videos',
            use_cdn=True,
            expiry_hours=24
        )
    
    def get_encryption_key_url(self):
        """Get SAS URL for encryption key (required for HLS playback)."""
        if self.status != 'completed':
            return None
        
        from .azure_storage import azure_storage
        
        blob_path = f"{self.output_prefix}/cmaf/encryption.key"
        return azure_storage.get_blob_url_with_sas(
            blob_name=blob_path,
            container_name='processed-videos',
            use_cdn=True,
            expiry_hours=24
        )
```

Run migrations:
```bash
python manage.py makemigrations
python manage.py migrate
```

---

## Submitting Video Jobs

### 2. Video Upload & Job Submission

Create `yourapp/services.py`:

```python
import uuid
import json
import base64
from datetime import datetime
from django.utils import timezone
from .models import VideoProcessingJob
from .azure_storage import azure_storage
import logging

logger = logging.getLogger(__name__)


class VideoProcessingService:
    """Service for submitting and managing video processing jobs."""
    
    @staticmethod
    def upload_and_submit_job(user, video_file, title, description=""):
        """
        Upload raw video to Azure Storage and submit processing job.
        
        Args:
            user: Django User instance
            video_file: UploadedFile from request.FILES
            title: Video title
            description: Video description (optional)
            
        Returns:
            VideoProcessingJob instance
        """
        # Generate unique job ID
        job_id = f"job-{uuid.uuid4()}"
        
        # Generate storage paths
        # Format: videos/{user_id}/{timestamp}/{filename}
        timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
        filename = video_file.name
        raw_video_path = f"videos/{user.id}/{timestamp}/{filename}"
        output_prefix = f"videos/{user.id}/{timestamp}/{job_id}"
        
        try:
            # 1. Upload raw video to blob storage
            logger.info(f"Uploading raw video: {raw_video_path}")
            blob_client = azure_storage.raw_container.get_blob_client(raw_video_path)
            blob_client.upload_blob(video_file, overwrite=True)
            
            # 2. Create database record
            job = VideoProcessingJob.objects.create(
                job_id=job_id,
                user=user,
                title=title,
                description=description,
                raw_video_path=raw_video_path,
                output_prefix=output_prefix,
                status='pending',
                file_size_bytes=video_file.size
            )
            
            # 3. Submit to processing queue
            VideoProcessingService.submit_to_queue(job)
            
            logger.info(f"Job submitted successfully: {job_id}")
            return job
            
        except Exception as e:
            logger.error(f"Failed to submit job: {str(e)}")
            raise
    
    @staticmethod
    def submit_to_queue(job):
        """
        Submit job message to Azure Storage Queue.
        
        Message format matches worker's JobMessage schema:
        {
            "jobId": "unique-job-identifier",
            "inputBlob": "path/to/video.mp4",
            "outputPrefix": "output/path/job-123"
        }
        """
        message = {
            "jobId": job.job_id,
            "inputBlob": job.raw_video_path,
            "outputPrefix": job.output_prefix
        }
        
        # Convert to JSON and base64 encode (Azure Queue requirement)
        message_json = json.dumps(message)
        message_base64 = base64.b64encode(message_json.encode('utf-8')).decode('utf-8')
        
        try:
            # Send to queue
            azure_storage.queue.send_message(message_base64)
            
            # Update job status
            job.status = 'queued'
            job.queued_at = timezone.now()
            job.save()
            
            logger.info(f"Job queued: {job.job_id}")
            
        except Exception as e:
            job.status = 'failed'
            job.error_message = f"Failed to queue: {str(e)}"
            job.save()
            logger.error(f"Failed to queue job {job.job_id}: {str(e)}")
            raise
    
    @staticmethod
    def check_job_status(job_id):
        """
        Check if job is complete by looking for _SUCCESS marker in blob storage.
        
        Returns:
            tuple: (status, error_message)
        """
        try:
            job = VideoProcessingJob.objects.get(job_id=job_id)
            
            # Check for success marker in blob storage
            success_marker = f"{job.output_prefix}/cmaf/_SUCCESS"
            blob_client = azure_storage.processed_container.get_blob_client(success_marker)
            
            try:
                blob_client.get_blob_properties()
                # Success marker exists - job completed
                if job.status != 'completed':
                    job.status = 'completed'
                    job.completed_at = timezone.now()
                    job.save()
                    logger.info(f"Job completed: {job_id}")
                
                return 'completed', None
                
            except Exception:
                # Success marker doesn't exist yet
                # Job is still queued or processing
                return job.status, job.error_message
                
        except VideoProcessingJob.DoesNotExist:
            return 'not_found', 'Job not found'
        except Exception as e:
            logger.error(f"Error checking job status: {str(e)}")
            return 'error', str(e)
```

---

## Django Views & API Endpoints

### 3. REST API Views

Create `yourapp/views.py`:

```python
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from .models import VideoProcessingJob
from .services import VideoProcessingService
from .serializers import VideoProcessingJobSerializer
import logging

logger = logging.getLogger(__name__)


class VideoProcessingJobViewSet(viewsets.ModelViewSet):
    """API endpoints for video processing jobs."""
    
    permission_classes = [IsAuthenticated]
    serializer_class = VideoProcessingJobSerializer
    
    def get_queryset(self):
        """Return jobs for current user only."""
        return VideoProcessingJob.objects.filter(user=self.request.user)
    
    def create(self, request):
        """
        Upload video and submit processing job.
        
        POST /api/videos/jobs/
        
        Form Data:
            - video: Video file (multipart/form-data)
            - title: Video title
            - description: Video description (optional)
        
        Response:
            {
                "job_id": "job-abc123",
                "status": "queued",
                "created_at": "2026-01-05T10:30:00Z",
                "title": "My Video",
                ...
            }
        """
        video_file = request.FILES.get('video')
        title = request.data.get('title')
        description = request.data.get('description', '')
        
        if not video_file:
            return Response(
                {'error': 'Video file is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        if not title:
            return Response(
                {'error': 'Title is required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            job = VideoProcessingService.upload_and_submit_job(
                user=request.user,
                video_file=video_file,
                title=title,
                description=description
            )
            
            serializer = self.get_serializer(job)
            return Response(serializer.data, status=status.HTTP_201_CREATED)
            
        except Exception as e:
            logger.error(f"Failed to create job: {str(e)}")
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=True, methods=['get'])
    def status(self, request, pk=None):
        """
        Check job processing status.
        
        GET /api/videos/jobs/{job_id}/status/
        
        Response:
            {
                "job_id": "job-abc123",
                "status": "completed",
                "completed_at": "2026-01-05T10:35:00Z",
                "master_playlist_url": "https://cdn.../master.m3u8?sas=...",
                "dash_manifest_url": "https://cdn.../manifest.mpd?sas=...",
                ...
            }
        """
        job = self.get_object()
        
        # Check blob storage for actual status
        actual_status, error_msg = VideoProcessingService.check_job_status(job.job_id)
        
        # Refresh from database
        job.refresh_from_db()
        
        serializer = self.get_serializer(job)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def playback_info(self, request, pk=None):
        """
        Get video playback information with fresh SAS tokens.
        
        GET /api/videos/jobs/{job_id}/playback_info/
        
        Response:
            {
                "job_id": "job-abc123",
                "status": "completed",
                "hls_url": "https://cdn.../master.m3u8?sas=...",
                "dash_url": "https://cdn.../manifest.mpd?sas=...",
                "encryption_key_url": "https://cdn.../encryption.key?sas=...",
                "token_expiry_hours": 24
            }
        """
        job = self.get_object()
        
        if job.status != 'completed':
            return Response(
                {'error': 'Video processing not complete'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        return Response({
            'job_id': job.job_id,
            'status': job.status,
            'title': job.title,
            'hls_url': job.master_playlist_url,
            'dash_url': job.dash_manifest_url,
            'encryption_key_url': job.get_encryption_key_url(),
            'token_expiry_hours': 24,
            'created_at': job.created_at,
            'completed_at': job.completed_at
        })
```

### 4. Serializers

Create `yourapp/serializers.py`:

```python
from rest_framework import serializers
from .models import VideoProcessingJob


class VideoProcessingJobSerializer(serializers.ModelSerializer):
    """Serializer for video processing jobs."""
    
    master_playlist_url = serializers.ReadOnlyField()
    dash_manifest_url = serializers.ReadOnlyField()
    encryption_key_url = serializers.SerializerMethodField()
    
    class Meta:
        model = VideoProcessingJob
        fields = [
            'job_id', 'title', 'description', 'status', 'error_message',
            'created_at', 'updated_at', 'queued_at', 'completed_at',
            'duration_seconds', 'file_size_bytes',
            'master_playlist_url', 'dash_manifest_url', 'encryption_key_url'
        ]
        read_only_fields = [
            'job_id', 'status', 'error_message', 'created_at', 'updated_at',
            'queued_at', 'completed_at', 'duration_seconds', 'file_size_bytes'
        ]
    
    def get_encryption_key_url(self, obj):
        """Get encryption key URL with SAS token."""
        return obj.get_encryption_key_url()
```

### 5. URL Configuration

Add to `yourapp/urls.py`:

```python
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import VideoProcessingJobViewSet

router = DefaultRouter()
router.register(r'jobs', VideoProcessingJobViewSet, basename='video-job')

urlpatterns = [
    path('api/videos/', include(router.urls)),
]
```

---

## Checking Job Status

### Polling Method (Simple)

Frontend can poll the status endpoint:

```javascript
// Example: Poll job status every 5 seconds
async function pollJobStatus(jobId) {
    const response = await fetch(`/api/videos/jobs/${jobId}/status/`, {
        headers: {
            'Authorization': `Bearer ${authToken}`
        }
    });
    
    const data = await response.json();
    
    if (data.status === 'completed') {
        console.log('Video ready!', data.master_playlist_url);
        return data;
    } else if (data.status === 'failed') {
        console.error('Processing failed:', data.error_message);
        return data;
    } else {
        // Still processing, poll again
        setTimeout(() => pollJobStatus(jobId), 5000);
    }
}
```

---

## Webhook Notifications

The video processing worker **automatically sends webhook notifications** when a job completes (success or failure). This enables real-time updates to the frontend without polling.

### Webhook Payload

#### Success Payload
```json
{
    "job_id": "job-abc123",
    "status": "completed",
    "timestamp": "2026-01-05T10:35:00Z",
    "output_path": "videos/123/20260105-103000/job-abc123/cmaf",
    "hls_manifest": "videos/123/20260105-103000/job-abc123/cmaf/master.m3u8",
    "dash_manifest": "videos/123/20260105-103000/job-abc123/cmaf/manifest.mpd",
    "encryption_key": "videos/123/20260105-103000/job-abc123/cmaf/encryption.key"
}
```

#### Failure Payload
```json
{
    "job_id": "job-abc123",
    "status": "failed",
    "timestamp": "2026-01-05T10:35:00Z",
    "error_message": "FFmpeg video transcode failed for 1080p: ..."
}
```

### Webhook Headers

| Header | Description |
|--------|-------------|
| `Content-Type` | `application/json` |
| `X-Webhook-Signature` | HMAC-SHA256 signature of payload (if `WEBHOOK_SECRET` is configured) |
| `X-Job-Id` | The job identifier for easy routing |

### Worker Environment Variables

Configure these in your Container App Job:

```bash
# Required: Your Django backend webhook endpoint
WEBHOOK_URL=https://your-backend.com/api/videos/webhook/

# Optional: Shared secret for signature verification
WEBHOOK_SECRET=your-shared-secret-here
```

### Django Webhook Endpoint

Add to `yourapp/views.py`:

```python
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from django.utils import timezone
from django.conf import settings
import hmac
import hashlib
import logging

logger = logging.getLogger(__name__)


class VideoProcessingWebhookView(APIView):
    """
    Webhook endpoint for video processing completion notifications.
    
    POST /api/videos/webhook/
    
    Called by the video processing worker when a job completes or fails.
    """
    
    # Allow unauthenticated access (security via signature verification)
    permission_classes = [AllowAny]
    
    @method_decorator(csrf_exempt)
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)
    
    def post(self, request):
        """Handle webhook from video processor worker."""
        
        # Verify webhook signature
        if hasattr(settings, 'VIDEO_PROCESSOR_WEBHOOK_SECRET') and settings.VIDEO_PROCESSOR_WEBHOOK_SECRET:
            signature = request.headers.get('X-Webhook-Signature', '')
            if not self._verify_signature(request.body, signature, settings.VIDEO_PROCESSOR_WEBHOOK_SECRET):
                logger.warning("webhook_invalid_signature", job_id=request.data.get('job_id'))
                return Response({'error': 'Invalid signature'}, status=403)
        
        job_id = request.data.get('job_id')
        webhook_status = request.data.get('status')
        error_message = request.data.get('error_message')
        output_path = request.data.get('output_path')
        
        if not job_id or not webhook_status:
            return Response({'error': 'Missing job_id or status'}, status=400)
        
        try:
            from .models import VideoProcessingJob
            job = VideoProcessingJob.objects.get(job_id=job_id)
            
            if webhook_status == 'completed':
                job.status = 'completed'
                job.completed_at = timezone.now()
                if output_path:
                    job.output_prefix = output_path.replace('/cmaf', '')
                logger.info(f"Webhook: Job completed - {job_id}")
                
            elif webhook_status == 'failed':
                job.status = 'failed'
                job.error_message = error_message
                logger.error(f"Webhook: Job failed - {job_id}: {error_message}")
            
            job.save()
            
            # Notify frontend via WebSocket, Server-Sent Events, or push notification
            self._notify_frontend(job)
            
            return Response({'status': 'received'}, status=200)
            
        except VideoProcessingJob.DoesNotExist:
            logger.error(f"Webhook: Job not found - {job_id}")
            return Response({'error': 'Job not found'}, status=404)
        except Exception as e:
            logger.error(f"Webhook error: {str(e)}")
            return Response({'error': str(e)}, status=500)
    
    def _verify_signature(self, payload: bytes, signature: str, secret: str) -> bool:
        """Verify HMAC-SHA256 signature for webhook security."""
        if not signature:
            return False
        expected = hmac.new(
            secret.encode('utf-8'),
            payload,
            hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
    
    def _notify_frontend(self, job):
        """
        Notify the frontend about job status change.
        
        Options:
        1. WebSocket (Django Channels)
        2. Server-Sent Events
        3. Push notification
        4. Update a shared state (Redis pub/sub)
        
        Example with Django Channels:
        """
        # from channels.layers import get_channel_layer
        # from asgiref.sync import async_to_sync
        # 
        # channel_layer = get_channel_layer()
        # async_to_sync(channel_layer.group_send)(
        #     f"user_{job.user.id}",
        #     {
        #         "type": "video_status_update",
        #         "job_id": job.job_id,
        #         "status": job.status,
        #         "error_message": job.error_message,
        #     }
        # )
        pass
```

Add to `yourapp/urls.py`:
```python
from .views import VideoProcessingWebhookView

urlpatterns = [
    # ... other urls
    path('api/videos/webhook/', VideoProcessingWebhookView.as_view(), name='video-webhook'),
]
```

Add to `settings.py`:
```python
# Webhook secret (must match WEBHOOK_SECRET in video processor)
VIDEO_PROCESSOR_WEBHOOK_SECRET = os.environ.get('VIDEO_PROCESSOR_WEBHOOK_SECRET', '')
```

### Frontend Real-time Updates

#### Option 1: WebSocket (Recommended for Real-time)

```javascript
// Using Django Channels WebSocket
const socket = new WebSocket(`wss://your-backend.com/ws/videos/`);

socket.onmessage = (event) => {
    const data = JSON.parse(event.data);
    
    if (data.type === 'video_status_update') {
        if (data.status === 'completed') {
            showSuccessNotification(`Video "${data.title}" is ready!`);
            refreshVideoList();
        } else if (data.status === 'failed') {
            showErrorNotification(`Video processing failed: ${data.error_message}`);
        }
    }
};
```

#### Option 2: Polling (Simpler)

```javascript
// Poll status endpoint every 5 seconds
async function pollJobStatus(jobId) {
    const response = await fetch(`/api/videos/jobs/${jobId}/status/`);
    const data = await response.json();
    
    if (data.status === 'completed') {
        showSuccessNotification('Video is ready!');
        return data;
    } else if (data.status === 'failed') {
        showErrorNotification(`Error: ${data.error_message}`);
        return data;
    }
    
    // Still processing, poll again
    setTimeout(() => pollJobStatus(jobId), 5000);
}
```

---

## Serving Videos to Users

### Video Player Integration

#### HLS.js Player Example (Frontend)

```html
<!-- video-player.html -->
<!DOCTYPE html>
<html>
<head>
    <title>Video Player</title>
    <script src="https://cdn.jsdelivr.net/npm/hls.js@latest"></script>
</head>
<body>
    <video id="video" controls width="100%"></video>
    
    <script>
        // Get playback info from backend API
        async function loadVideo(jobId) {
            const response = await fetch(`/api/videos/jobs/${jobId}/playback_info/`, {
                headers: {
                    'Authorization': `Bearer ${authToken}`
                }
            });
            
            const data = await response.json();
            
            if (data.status !== 'completed') {
                alert('Video not ready yet');
                return;
            }
            
            // Initialize HLS player
            const video = document.getElementById('video');
            const hlsUrl = data.hls_url;
            
            if (Hls.isSupported()) {
                const hls = new Hls({
                    xhrSetup: function(xhr, url) {
                        // HLS.js will automatically request encryption.key
                        // SAS token is included in the encryption_key_url
                    }
                });
                
                hls.loadSource(hlsUrl);
                hls.attachMedia(video);
                
                hls.on(Hls.Events.MANIFEST_PARSED, function() {
                    console.log('Video loaded successfully');
                });
                
                hls.on(Hls.Events.ERROR, function(event, data) {
                    console.error('HLS error:', data);
                });
                
            } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
                // Native HLS support (Safari)
                video.src = hlsUrl;
            }
        }
        
        // Load video on page load
        const jobId = '{{ job_id }}';  // From Django template context
        loadVideo(jobId);
    </script>
</body>
</html>
```

#### Django Template View

```python
# views.py
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required

@login_required
def video_player(request, job_id):
    """Render video player page."""
    job = get_object_or_404(
        VideoProcessingJob,
        job_id=job_id,
        user=request.user
    )
    
    if job.status != 'completed':
        return render(request, 'video_processing.html', {'job': job})
    
    return render(request, 'video_player.html', {
        'job': job,
        'job_id': job.job_id
    })
```

### SAS Token Refresh

Since SAS tokens expire, implement token refresh for long viewing sessions:

```javascript
// Refresh SAS tokens before expiry (e.g., every 20 hours for 24-hour tokens)
async function refreshPlaybackTokens(jobId) {
    const response = await fetch(`/api/videos/jobs/${jobId}/playback_info/`);
    const data = await response.json();
    
    // Update HLS source with new SAS tokens
    hls.loadSource(data.hls_url);
}

// Refresh every 20 hours
setInterval(() => refreshPlaybackTokens(jobId), 20 * 60 * 60 * 1000);
```

---

## Security & Best Practices

### 1. SAS Token Security

### DO:
- Generate SAS tokens with minimal permissions (read-only)
- Use short expiry times (1-24 hours)
- Generate tokens on-demand per request
- Use Azure Front Door CDN for DDoS protection

### DON'T:
- Store SAS tokens in database
- Share tokens between users
- Use account-level SAS tokens (use blob-level)
- Expose storage account keys to frontend

### 2. Access Control

Implement authorization checks:

```python
# In views.py
def get_queryset(self):
    """Ensure users can only access their own videos."""
    return VideoProcessingJob.objects.filter(user=self.request.user)

# Or for shared videos:
def get_queryset(self):
    return VideoProcessingJob.objects.filter(
        models.Q(user=self.request.user) | 
        models.Q(is_public=True)
    )
```

### 3. Rate Limiting

Add rate limiting to prevent abuse:

```python
# settings.py
REST_FRAMEWORK = {
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle'
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': '10/hour',
        'user': '100/hour',
        'video_upload': '10/day'  # Custom rate for video uploads
    }
}
```

### 4. File Validation

Validate uploaded videos:

```python
# services.py
def validate_video_file(video_file):
    """Validate video file before upload."""
    
    # Check file size (e.g., max 2GB)
    max_size = 2 * 1024 * 1024 * 1024  # 2GB
    if video_file.size > max_size:
        raise ValueError(f"File too large. Max size: {max_size / (1024**3)}GB")
    
    # Check file extension
    allowed_extensions = ['.mp4', '.mov', '.avi', '.mkv', '.webm']
    ext = os.path.splitext(video_file.name)[1].lower()
    if ext not in allowed_extensions:
        raise ValueError(f"Invalid file type. Allowed: {', '.join(allowed_extensions)}")
    
    # Check MIME type
    allowed_mimetypes = ['video/mp4', 'video/quicktime', 'video/x-msvideo', 'video/webm']
    if video_file.content_type not in allowed_mimetypes:
        raise ValueError(f"Invalid MIME type: {video_file.content_type}")
    
    return True
```

---

## Error Handling

### Common Errors & Solutions

| Error | Cause | Solution |
|-------|-------|----------|
| `BlobNotFoundError` | Video not uploaded | Check `raw_video_path` exists before queuing |
| `QueueConnectionError` | Invalid credentials | Verify `AZURE_STORAGE_CONNECTION_STRING` or Managed Identity |
| `SAS token expired` | Token validity exceeded | Regenerate SAS token via `/playback_info/` endpoint |
| `Job stuck in 'queued'` | Worker not running | Check Azure Container App Job status |
| `HLS playback fails` | CORS issue or missing SAS | Ensure CDN has CORS enabled, check SAS token |

### Retry Logic

Implement automatic retries for failed jobs:

```python
# services.py
@staticmethod
def retry_failed_job(job_id):
    """Retry a failed video processing job."""
    job = VideoProcessingJob.objects.get(job_id=job_id)
    
    if job.status != 'failed':
        raise ValueError("Only failed jobs can be retried")
    
    # Reset status
    job.status = 'pending'
    job.error_message = None
    job.save()
    
    # Resubmit to queue
    VideoProcessingService.submit_to_queue(job)
    
    logger.info(f"Job retried: {job_id}")
```

---

## Monitoring & Debugging

### 1. Logging

Enable structured logging in Django:

```python
# settings.py
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'pythonjsonlogger.jsonlogger.JsonFormatter',
            'format': '%(asctime)s %(name)s %(levelname)s %(message)s'
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json',
        },
    },
    'loggers': {
        'yourapp': {
            'handlers': ['console'],
            'level': 'INFO',
        },
    },
}
```

### 2. Monitoring Queries

Check job statistics:

```python
# In Django shell or admin
from yourapp.models import VideoProcessingJob
from django.db.models import Count, Avg
from datetime import timedelta
from django.utils import timezone

# Jobs by status
VideoProcessingJob.objects.values('status').annotate(count=Count('id'))

# Average processing time
completed_jobs = VideoProcessingJob.objects.filter(status='completed')
avg_time = completed_jobs.aggregate(
    avg_duration=Avg(models.F('completed_at') - models.F('queued_at'))
)

# Failed jobs in last 24 hours
failed_recent = VideoProcessingJob.objects.filter(
    status='failed',
    created_at__gte=timezone.now() - timedelta(hours=24)
)
```

### 3. Azure Storage Metrics

Monitor via Azure Portal:
- Queue length (should be low if workers are healthy)
- Blob storage ingress/egress
- CDN bandwidth usage
- Container App Job execution logs

### 4. Health Check Endpoint

```python
# views.py
from rest_framework.decorators import api_view

@api_view(['GET'])
def health_check(request):
    """Health check endpoint for video processing service."""
    
    try:
        # Check database
        VideoProcessingJob.objects.exists()
        
        # Check Azure Storage connectivity
        azure_storage.queue.get_queue_properties()
        
        # Check queue depth
        properties = azure_storage.queue.get_queue_properties()
        queue_length = properties.approximate_message_count
        
        return Response({
            'status': 'healthy',
            'database': 'ok',
            'azure_storage': 'ok',
            'queue_length': queue_length,
            'timestamp': timezone.now().isoformat()
        })
        
    except Exception as e:
        return Response({
            'status': 'unhealthy',
            'error': str(e)
        }, status=503)
```

---

## Example: Complete Integration Flow

### 1. Upload Video

```bash
curl -X POST http://localhost:8000/api/videos/jobs/ \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -F "video=@lecture-01.mp4" \
  -F "title=Introduction to Django" \
  -F "description=First lecture of the course"
```

Response:
```json
{
  "job_id": "job-550e8400-e29b-41d4-a716-446655440000",
  "title": "Introduction to Django",
  "status": "queued",
  "created_at": "2026-01-05T10:30:00Z",
  "queued_at": "2026-01-05T10:30:01Z",
  ...
}
```

### 2. Check Status

```bash
curl http://localhost:8000/api/videos/jobs/job-550e8400-e29b-41d4-a716-446655440000/status/ \
  -H "Authorization: Bearer YOUR_TOKEN"
```

Response (completed):
```json
{
  "job_id": "job-550e8400-e29b-41d4-a716-446655440000",
  "title": "Introduction to Django",
  "status": "completed",
  "queued_at": "2026-01-05T10:30:01Z",
  "completed_at": "2026-01-05T10:35:30Z",
  "master_playlist_url": "https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net/processed-videos/videos/123/20260105-103000/job-550e8400.../cmaf/master.m3u8?sv=2021-08-06&st=...",
  ...
}
```

### 3. Get Playback Info

```bash
curl http://localhost:8000/api/videos/jobs/job-550e8400-e29b-41d4-a716-446655440000/playback_info/ \
  -H "Authorization: Bearer YOUR_TOKEN"
```

Response:
```json
{
  "job_id": "job-550e8400-e29b-41d4-a716-446655440000",
  "status": "completed",
  "title": "Introduction to Django",
  "hls_url": "https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net/processed-videos/.../cmaf/master.m3u8?sas=...",
  "dash_url": "https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net/processed-videos/.../cmaf/manifest.mpd?sas=...",
  "encryption_key_url": "https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net/processed-videos/.../cmaf/encryption.key?sas=...",
  "token_expiry_hours": 24
}
```

### 4. Play Video

Use the `hls_url` in your video player (HLS.js, Video.js, etc.)

---

## Environment Variables Reference

### Django Backend (.env)

```bash
# Azure Storage
AZURE_STORAGE_ACCOUNT_NAME=mentlmsstorage
AZURE_STORAGE_ACCOUNT_URL=https://mentlmsstorage.blob.core.windows.net
AZURE_STORAGE_ACCOUNT_KEY=your-account-key-here  # For SAS generation
AZURE_QUEUE_NAME=video-jobs
RAW_VIDEOS_CONTAINER=raw-videos
PROCESSED_VIDEOS_CONTAINER=processed-videos

# CDN
AZURE_CDN_ENDPOINT=https://lms-video-afd-feb7brbre5cffvhd.z02.azurefd.net

# Webhook (optional)
VIDEO_PROCESSOR_WEBHOOK_SECRET=your-webhook-secret-here

# Django
DEBUG=False
SECRET_KEY=your-django-secret-key
ALLOWED_HOSTS=yourdomain.com
```

### Video Processing Worker

Already configured in ARM template and container environment variables.

---

## Troubleshooting

### Videos not processing?

1. Check Container App Job status in Azure Portal
2. Check queue message count: `az storage queue show --name video-jobs --account-name mentlmsstorage`
3. View job logs: Azure Portal → Container Apps Job → Logs
4. Verify Managed Identity has Storage Blob Data Contributor role

### SAS tokens not working?

1. Ensure `AZURE_STORAGE_ACCOUNT_KEY` is set in Django settings
2. Check token expiry (regenerate via `/playback_info/`)
3. Verify blob exists: `az storage blob list --container-name processed-videos`
4. Check CORS settings on storage account

### Videos won't play?

1. Verify `_SUCCESS` marker exists in blob storage
2. Check browser console for HLS.js errors
3. Test URL directly in browser (should download file)
4. Ensure encryption key is accessible with SAS token
5. Check CDN endpoint is reachable

---

## Next Steps

1. Implement Django models and views
2. Test video upload and job submission
3. Integrate frontend video player
4. (Optional): Add webhook support to worker
5. Configure CDN caching rules
6. Set up monitoring and alerts
7. Implement user notifications (email/WebSocket)
8. Add video analytics (view counts, watch time)

---

## Support & Resources

- **Azure Blob Storage**: https://docs.microsoft.com/azure/storage/blobs/
- **Azure Storage Queues**: https://docs.microsoft.com/azure/storage/queues/
- **SAS Tokens**: https://docs.microsoft.com/azure/storage/common/storage-sas-overview
- **HLS.js**: https://github.com/video-dev/hls.js/
- **Django REST Framework**: https://www.django-rest-framework.org/

---

**Last Updated**: January 5, 2026  
**Version**: 1.0.0
