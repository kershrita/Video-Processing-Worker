"""Utility functions for video processing worker."""

import base64
import json
from typing import Any, Dict
import structlog

logger = structlog.get_logger()


def decode_queue_message(message_content: str) -> Dict[str, Any]:
    """
    Decode and parse queue message content.
    
    Handles both base64-encoded and plain JSON messages.
    Azure Queue SDK auto-decodes, but CLI tools may send base64.
    
    Args:
        message_content: Raw message content from queue
        
    Returns:
        Parsed message dictionary
        
    Raises:
        ValueError: If message cannot be decoded or parsed
    """
    try:
        # Try to decode as base64 first
        try:
            decoded = base64.b64decode(message_content).decode('utf-8')
            message_data = json.loads(decoded)
            logger.debug("decoded_base64_message")
            return message_data
        except Exception:
            # If not base64, try parsing as regular JSON
            message_data = json.loads(message_content)
            logger.debug("decoded_plain_json_message")
            return message_data
    except json.JSONDecodeError as e:
        logger.error("json_decode_failed", error=str(e), message=message_content[:200])
        raise ValueError(f"Invalid JSON in message: {e}")
    except Exception as e:
        logger.error("message_decode_failed", error=str(e))
        raise ValueError(f"Failed to decode message: {e}")


def configure_logging() -> None:
    """Configure structured JSON logging with timestamps."""
    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.add_log_level,
            structlog.processors.JSONRenderer()
        ]
    )
