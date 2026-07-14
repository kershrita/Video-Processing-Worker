"""Webhook notification client for backend communication."""

import hmac
import hashlib
import json
from datetime import datetime
import requests
import structlog

from config import WEBHOOK_TIMEOUT
from models import WebhookPayload

logger = structlog.get_logger()


class WebhookClient:
    """Handles webhook notifications to backend service."""
    
    def __init__(self, webhook_url: str, webhook_secret: str = ""):
        """
        Initialize webhook client.
        
        Args:
            webhook_url: URL to send webhook notifications to
            webhook_secret: Secret for HMAC-SHA256 signature (optional)
        """
        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        
        if webhook_url:
            logger.info("webhook_client_initialized", webhook_url=webhook_url)
        else:
            logger.warning("webhook_disabled", message="No webhook URL configured")
    
    def send_progress(self, job_id: str, status: str, progress: int, message: str) -> bool:
        """
        Send progress notification to backend.
        
        Args:
            job_id: Job identifier
            status: Current status (downloading, transcoding, packaging, uploading)
            progress: Progress percentage (0-100)
            message: Human-readable progress message
            
        Returns:
            True if webhook sent successfully, False otherwise
        """
        payload = WebhookPayload(
            job_id=job_id,
            status=status,
            timestamp=datetime.utcnow().isoformat() + "Z",
            progress=progress,
            message=message
        )
        
        return self._send_webhook(payload)
    
    def send_success(self, job_id: str, output_path: str) -> bool:
        """
        Send success notification to backend.
        
        Args:
            job_id: Job identifier
            output_path: Path to processed video outputs
            
        Returns:
            True if webhook sent successfully, False otherwise
        """
        payload = WebhookPayload(
            job_id=job_id,
            status="completed",
            timestamp=datetime.utcnow().isoformat() + "Z",
            progress=100,
            message="Video processing completed successfully",
            output_path=output_path,
            hls_manifest=f"{output_path}/master.m3u8",
            dash_manifest=f"{output_path}/manifest.mpd",
            encryption_key=f"{output_path}/encryption.key"
        )
        
        return self._send_webhook(payload)
    
    def send_failure(self, job_id: str, error_message: str) -> bool:
        """
        Send failure notification to backend.
        
        Args:
            job_id: Job identifier
            error_message: Error description
            
        Returns:
            True if webhook sent successfully, False otherwise
        """
        payload = WebhookPayload(
            job_id=job_id,
            status="failed",
            timestamp=datetime.utcnow().isoformat() + "Z",
            error_message=error_message
        )
        
        return self._send_webhook(payload)
    
    def _send_webhook(self, payload: WebhookPayload) -> bool:
        """
        Send webhook with HMAC signature.
        
        Args:
            payload: Webhook payload to send
            
        Returns:
            True if webhook sent successfully, False otherwise
        """
        if not self.webhook_url:
            logger.info("webhook_skipped", reason="No webhook URL configured")
            return False
        
        # Convert payload to JSON
        payload_json = payload.model_dump_json(exclude_none=True, by_alias=False)
        
        # Generate HMAC signature for security
        signature = ""
        if self.webhook_secret:
            signature = hmac.new(
                self.webhook_secret.encode('utf-8'),
                payload_json.encode('utf-8'),
                hashlib.sha256
            ).hexdigest()
        
        headers = {
            "Content-Type": "application/json",
            "X-Webhook-Signature": signature,
            "X-Job-Id": payload.job_id
        }
        
        try:
            response = requests.post(
                self.webhook_url,
                data=payload_json,
                headers=headers,
                timeout=WEBHOOK_TIMEOUT
            )
            
            if 200 <= response.status_code < 300:
                logger.info(
                    "webhook_sent",
                    job_id=payload.job_id,
                    status=payload.status,
                    response_code=response.status_code
                )
                return True
            else:
                logger.error(
                    "webhook_failed",
                    job_id=payload.job_id,
                    status=payload.status,
                    response_code=response.status_code,
                    response_body=response.text[:500]
                )
                return False
                
        except requests.exceptions.Timeout:
            logger.error("webhook_timeout", job_id=payload.job_id, url=self.webhook_url)
            return False
        except requests.exceptions.RequestException as e:
            logger.error("webhook_error", job_id=payload.job_id, error=str(e))
            return False
