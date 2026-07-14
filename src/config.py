"""Configuration management for video processing worker."""

import os
from typing import Dict
from pydantic_settings import BaseSettings, SettingsConfigDict


class VideoResolution:
    """Video resolution configuration."""
    
    def __init__(self, width: int, height: int, bitrate: str):
        self.width = width
        self.height = height
        self.bitrate = bitrate


class Settings(BaseSettings):
    """Application settings with environment variable support."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Azure Storage Configuration
    azure_storage_account: str = ""
    azure_storage_connection_string: str = ""
    azure_client_id: str = ""
    azure_queue_name: str = ""
    raw_container: str = ""
    processed_container: str = ""
    
    # Webhook Configuration
    webhook_url: str = ""
    webhook_secret: str = ""
    
    def validate_required_settings(self) -> None:
        """Validate that required settings are present."""
        missing = []
        if not self.azure_queue_name:
            missing.append("AZURE_QUEUE_NAME")
        if not self.raw_container:
            missing.append("RAW_CONTAINER")
        if not self.processed_container:
            missing.append("PROCESSED_CONTAINER")
        
        if missing:
            raise ValueError(f"Missing required environment variables: {', '.join(missing)}")


# Video encoding constants
VIDEO_RESOLUTIONS: Dict[str, VideoResolution] = {
    "1080": VideoResolution(width=1920, height=1080, bitrate="5000k"),
    "720": VideoResolution(width=1280, height=720, bitrate="2800k"),
    "480": VideoResolution(width=854, height=480, bitrate="800k"),
    "360": VideoResolution(width=640, height=360, bitrate="800k"),
}

# Audio encoding constants
AUDIO_BITRATE = "128k"
AUDIO_SAMPLE_RATE = "48000"
AUDIO_CHANNELS = "2"

# FFmpeg GOP settings (Group of Pictures)
GOP_DURATION_SECONDS = 2  # Keyframe interval in seconds
GOP_SIZE_24FPS = 48  # GOP size for 24fps content (2 seconds * 24fps)
FRAGMENT_DURATION_MICROSECONDS = 2000000  # 2 seconds in microseconds

# Shaka Packager settings
SEGMENT_DURATION_SECONDS = 4  # CMAF segment duration
FRAGMENT_DURATION_SECONDS = 4  # Fragment duration for packaging

# Timeout settings (in seconds)
VIDEO_TRANSCODE_TIMEOUT = 7200  # 2 hours for video transcoding
AUDIO_TRANSCODE_TIMEOUT = 3600  # 1 hour for audio transcoding
PACKAGING_TIMEOUT = 3600  # 1 hour for packaging
WEBHOOK_TIMEOUT = 30  # 30 seconds for webhook requests
QUEUE_VISIBILITY_TIMEOUT = 3600  # 1 hour for queue message visibility

# Encryption settings
ENCRYPTION_KEY_SIZE_BYTES = 16  # AES-128 requires 16 bytes
PROTECTION_SCHEME = "cbcs"  # CMAF-compatible encryption scheme

# Working directory
WORK_DIR_BASE = "/tmp/work"
