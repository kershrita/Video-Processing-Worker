"""Azure Blob Storage operations for video processing."""

from pathlib import Path
from azure.storage.blob import ContainerClient
import structlog

logger = structlog.get_logger()


class StorageService:
    """Handles blob storage operations for video files."""
    
    def __init__(self, raw_container: ContainerClient, processed_container: ContainerClient):
        """
        Initialize storage service with container clients.
        
        Args:
            raw_container: Container client for raw video files
            processed_container: Container client for processed video files
        """
        self.raw_container = raw_container
        self.processed_container = processed_container
    
    def check_job_completed(self, output_prefix: str) -> bool:
        """
        Check if job has already been completed by looking for _SUCCESS marker.
        
        This enables idempotent job processing - if the job was already completed,
        we can skip processing and just return success.
        
        Args:
            output_prefix: Output path prefix (e.g., "jobs/123/cmaf")
            
        Returns:
            True if job already completed, False otherwise
        """
        success_marker = f"{output_prefix}/_SUCCESS"
        blob_client = self.processed_container.get_blob_client(success_marker)
        
        try:
            blob_client.get_blob_properties()
            logger.info("job_already_completed", output_prefix=output_prefix)
            return True
        except Exception:
            # Blob doesn't exist - job not completed
            return False
    
    def download_video(self, blob_name: str, local_path: Path) -> None:
        """
        Download input video from raw videos container.
        
        Args:
            blob_name: Name of the blob to download
            local_path: Local path to save the downloaded file
            
        Raises:
            RuntimeError: If download fails
        """
        logger.info("downloading_input", blob_name=blob_name, local_path=str(local_path))
        
        blob_client = self.raw_container.get_blob_client(blob_name)
        
        try:
            with open(local_path, "wb") as f:
                download_stream = blob_client.download_blob()
                download_stream.readinto(f)
            
            file_size = local_path.stat().st_size
            logger.info(
                "download_complete",
                blob_name=blob_name,
                size_mb=round(file_size / (1024 * 1024), 2)
            )
        except Exception as e:
            logger.error("download_failed", blob_name=blob_name, error=str(e))
            raise RuntimeError(f"Failed to download {blob_name}: {e}")
    
    def upload_directory(self, local_dir: Path, output_prefix: str) -> None:
        """
        Upload all files from a directory to blob storage recursively.
        
        Preserves the directory structure within the output prefix.
        Creates a _SUCCESS marker after successful upload.
        
        Args:
            local_dir: Local directory containing files to upload
            output_prefix: Blob path prefix (e.g., "jobs/123/cmaf")
            
        Raises:
            RuntimeError: If upload fails
        """
        # Strip trailing slash from output_prefix to avoid double slashes
        output_prefix = output_prefix.rstrip("/")
        
        files = sorted(local_dir.rglob("*"))
        file_list = [f for f in files if f.is_file()]
        
        logger.info(
            "uploading_outputs",
            num_files=len(file_list),
            output_prefix=output_prefix
        )
        
        for file_path in file_list:
            # Preserve subdirectory structure
            relative_path = file_path.relative_to(local_dir)
            blob_name = f"{output_prefix}/{relative_path.as_posix()}"
            self._upload_file(file_path, blob_name)
        
        # Upload success marker to indicate completion
        self._create_success_marker(output_prefix)
        
        logger.info("upload_complete", output_prefix=output_prefix)
    
    def _upload_file(self, file_path: Path, blob_name: str) -> None:
        """
        Upload a single file to blob storage.
        
        Args:
            file_path: Local file path
            blob_name: Blob name (path in container)
            
        Raises:
            RuntimeError: If upload fails
        """
        blob_client = self.processed_container.get_blob_client(blob_name)
        
        try:
            with open(file_path, "rb") as f:
                blob_client.upload_blob(f, overwrite=True)
            
            logger.info(
                "file_uploaded",
                file=file_path.name,
                blob=blob_name,
                size_bytes=file_path.stat().st_size
            )
        except Exception as e:
            logger.error("upload_failed", file=file_path.name, blob=blob_name, error=str(e))
            raise RuntimeError(f"Failed to upload {file_path.name}: {e}")
    
    def _create_success_marker(self, output_prefix: str) -> None:
        """
        Create a _SUCCESS marker file to indicate job completion.
        
        Args:
            output_prefix: Output path prefix
        """
        success_marker = f"{output_prefix}/_SUCCESS"
        success_blob = self.processed_container.get_blob_client(success_marker)
        success_blob.upload_blob(b"", overwrite=True)
        logger.info("success_marker_created", marker=success_marker)
