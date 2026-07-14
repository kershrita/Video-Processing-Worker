"""Main video processing worker orchestration."""

import sys
import shutil
from pathlib import Path
from pydantic import ValidationError
import structlog
from dotenv import load_dotenv

from config import Settings, WORK_DIR_BASE, QUEUE_VISIBILITY_TIMEOUT
from models import JobMessage
from utils import decode_queue_message, configure_logging
from azure_clients import AzureClients
from storage_service import StorageService
from webhook_client import WebhookClient
from transcoder import Transcoder
from packager import Packager

# Load environment variables
load_dotenv()

# Configure logging
configure_logging()
logger = structlog.get_logger()


class VideoProcessingWorker:
    """Main worker for processing video jobs from Azure Storage Queue."""
    
    def __init__(self):
        """Initialize worker with Azure clients and settings."""
        # Load and validate settings
        self.settings = Settings()
        self.settings.validate_required_settings()
        
        # Initialize Azure clients
        self.azure_clients = AzureClients(self.settings)
        
        # Initialize services
        self.storage_service = StorageService(
            raw_container=self.azure_clients.raw_container,
            processed_container=self.azure_clients.processed_container
        )
        
        self.webhook_client = WebhookClient(
            webhook_url=self.settings.webhook_url,
            webhook_secret=self.settings.webhook_secret
        )
        
        logger.info("worker_initialized")
    
    def process_job(self, message_content: str) -> None:
        """
        Process a single video job.
        
        Args:
            message_content: Raw queue message content
            
        Raises:
            ValueError: If message is invalid
            RuntimeError: If processing fails
        """
        # Parse and validate message
        try:
            message_data = decode_queue_message(message_content)
            job = JobMessage(**message_data)
        except (ValueError, ValidationError) as e:
            logger.error("invalid_message", error=str(e), message=message_content[:200])
            raise ValueError(f"Invalid job message: {e}")
        
        logger.info(
            "job_started",
            job_id=job.jobId,
            input_blob=job.inputBlob,
            output_prefix=job.outputPrefix
        )
        
        # Check if already completed (idempotency)
        # Output directly to job prefix (no /cmaf subdirectory)
        output_path = job.outputPrefix
        if self.storage_service.check_job_completed(output_path):
            logger.info("skipping_completed_job", job_id=job.jobId)
            # Still send success webhook for idempotent calls
            self.webhook_client.send_success(
                job_id=job.jobId,
                output_path=output_path
            )
            return
        
        # Create working directory
        work_dir = Path(WORK_DIR_BASE) / job.jobId
        work_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Send progress: downloading
            self.webhook_client.send_progress(
                job_id=job.jobId,
                status="downloading",
                progress=5,
                message="Downloading video from storage"
            )
            
            # Download input video
            input_file = work_dir / "input.mp4"
            self.storage_service.download_video(job.inputBlob, input_file)
            
            # Send progress: transcoding
            self.webhook_client.send_progress(
                job_id=job.jobId,
                status="transcoding",
                progress=20,
                message="Transcoding video to multiple resolutions"
            )
            
            # Transcode to fragmented MP4 files
            transcoder = Transcoder(work_dir)
            video_files, audio_file = transcoder.transcode_all(input_file)
            
            # Send progress: packaging
            self.webhook_client.send_progress(
                job_id=job.jobId,
                status="packaging",
                progress=70,
                message="Packaging as encrypted HLS/DASH streams"
            )
            
            # Package as encrypted CMAF (HLS + DASH)
            packager = Packager(work_dir)
            packaged_dir = packager.package_cmaf(video_files, audio_file)
            
            # Send progress: uploading
            self.webhook_client.send_progress(
                job_id=job.jobId,
                status="uploading",
                progress=90,
                message="Uploading processed files to storage"
            )
            
            # Upload all outputs to blob storage
            self.storage_service.upload_directory(packaged_dir, output_path)
            
            logger.info("job_completed", job_id=job.jobId)
            
            # Send success webhook
            self.webhook_client.send_success(
                job_id=job.jobId,
                output_path=output_path
            )
            
        except Exception as e:
            error_msg = str(e)
            logger.error("job_failed", job_id=job.jobId, error=error_msg)
            
            # Send failure webhook
            self.webhook_client.send_failure(
                job_id=job.jobId,
                error_message=error_msg
            )
            raise
        finally:
            # Clean up working directory
            if work_dir.exists():
                shutil.rmtree(work_dir, ignore_errors=True)
                logger.info("cleanup_complete", work_dir=str(work_dir))
    
    def run(self) -> None:
        """
        Main entry point - receive and process queue message.
        
        Exits with code 1 on failure.
        """
        job_id = None
        try:
            # Receive message from queue
            messages = self.azure_clients.queue.receive_messages(
                max_messages=1, 
                visibility_timeout=QUEUE_VISIBILITY_TIMEOUT
            )
            
            message = None
            for msg in messages:
                message = msg
                break
            
            if not message:
                logger.info("no_messages_in_queue")
                return
            
            logger.info(
                "message_received",
                message_id=message.id,
                dequeue_count=message.dequeue_count
            )
            
            # Try to extract job_id for error reporting
            try:
                message_data = decode_queue_message(message.content)
                job_id = message_data.get("jobId")
            except Exception:
                pass
            
            # Process the job
            self.process_job(message.content)
            
            # Delete message from queue on success
            self.azure_clients.queue.delete_message(message.id, message.pop_receipt)
            logger.info("message_deleted", message_id=message.id)
            
        except Exception as e:
            error_msg = str(e)
            logger.error("worker_error", error=error_msg, error_type=type(e).__name__)
            
            # Send failure webhook if we have a job_id
            if job_id:
                self.webhook_client.send_failure(
                    job_id=job_id,
                    error_message=error_msg
                )
            
            sys.exit(1)


def main():
    """Entry point for the worker."""
    try:
        worker = VideoProcessingWorker()
        worker.run()
    except Exception as e:
        logger.error("fatal_error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
