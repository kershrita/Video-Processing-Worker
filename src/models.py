"""Data models for video processing worker."""

from pydantic import BaseModel, Field


class JobMessage(BaseModel):
    """Schema for video processing job messages from Azure Storage Queue."""
    
    jobId: str = Field(..., min_length=1, description="Unique job identifier")
    inputBlob: str = Field(..., min_length=1, description="Path to input video blob in raw-videos container")
    outputPrefix: str = Field(..., min_length=1, description="Output path prefix in processed-videos container")


class WebhookPayload(BaseModel):
    """Schema for webhook notifications sent to backend."""
    
    job_id: str = Field(..., description="Job identifier")
    status: str = Field(..., description="Job status: 'downloading', 'transcoding', 'packaging', 'uploading', 'completed', or 'failed'")
    timestamp: str = Field(..., description="ISO 8601 timestamp")
    progress: int | None = Field(default=None, description="Progress percentage (0-100) for in-progress statuses")
    message: str | None = Field(default=None, description="Human-readable progress message")
    output_path: str | None = Field(default=None, description="Path to processed output (for completed jobs)")
    hls_manifest: str | None = Field(default=None, description="Path to HLS master playlist")
    dash_manifest: str | None = Field(default=None, description="Path to DASH manifest")
    encryption_key: str | None = Field(default=None, description="Path to encryption key file")
    error_message: str | None = Field(default=None, description="Error description (for failed jobs)")
