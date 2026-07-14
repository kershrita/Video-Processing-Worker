"""CMAF packaging with AES-128 encryption using Shaka Packager."""

import subprocess
import secrets
from typing import Dict, List
from pathlib import Path
import structlog

from config import (
    SEGMENT_DURATION_SECONDS,
    FRAGMENT_DURATION_SECONDS,
    ENCRYPTION_KEY_SIZE_BYTES,
    PROTECTION_SCHEME,
    PACKAGING_TIMEOUT
)

logger = structlog.get_logger()


class Packager:
    """Handles CMAF packaging with AES-128 encryption using Shaka Packager."""
    
    def __init__(self, work_dir: Path):
        """
        Initialize packager with working directory.
        
        Args:
            work_dir: Working directory for packaging outputs
        """
        self.work_dir = work_dir
        self.cmaf_dir = work_dir / "cmaf"
        self.cmaf_dir.mkdir(exist_ok=True)
    
    def package_cmaf(self, video_files: Dict[str, Path], audio_file: Path) -> Path:
        """
        Package video and audio into encrypted CMAF format.
        
        Generates:
        - HLS master playlist (master.m3u8)
        - DASH manifest (manifest.mpd)
        - Shared CMAF segments across both protocols
        - Encryption key file
        
        Args:
            video_files: Dictionary mapping resolution to video-only MP4 path
            audio_file: Path to audio-only MP4 file
            
        Returns:
            Path to the CMAF output directory
            
        Raises:
            RuntimeError: If packaging fails
        """
        # Generate encryption key and key ID
        encryption_key = secrets.token_bytes(ENCRYPTION_KEY_SIZE_BYTES)
        encryption_key_hex = encryption_key.hex()
        
        key_id = secrets.token_bytes(ENCRYPTION_KEY_SIZE_BYTES)
        key_id_hex = key_id.hex()
        
        # Write encryption key file for player access
        key_file = self.cmaf_dir / "encryption.key"
        with open(key_file, "wb") as f:
            f.write(encryption_key)
        
        logger.info(
            "generated_encryption_key",
            key_file=str(key_file),
            key_length=len(encryption_key)
        )
        
        # Build Shaka Packager command
        cmd = self._build_packager_command(
            video_files, 
            audio_file, 
            key_id_hex, 
            encryption_key_hex
        )
        
        logger.info(
            "packaging_cmaf",
            cmaf_dir=str(self.cmaf_dir),
            num_video_streams=len(video_files)
        )
        
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=PACKAGING_TIMEOUT
            )
            
            # Verify outputs exist
            master_playlist = self.cmaf_dir / "master.m3u8"
            dash_manifest = self.cmaf_dir / "manifest.mpd"
            
            if not master_playlist.exists():
                raise RuntimeError(f"HLS master playlist not created: {master_playlist}")
            if not dash_manifest.exists():
                raise RuntimeError(f"DASH manifest not created: {dash_manifest}")
            
            # Count generated files
            cmaf_files = list(self.cmaf_dir.rglob("*"))
            file_count = len([f for f in cmaf_files if f.is_file()])
            
            logger.info(
                "packaging_complete",
                cmaf_dir=str(self.cmaf_dir),
                num_files=file_count,
                master_playlist=str(master_playlist),
                dash_manifest=str(dash_manifest)
            )
            
            return self.cmaf_dir
            
        except subprocess.CalledProcessError as e:
            logger.error(
                "packaging_failed",
                error=e.stderr[-1000:] if e.stderr else "",
                returncode=e.returncode,
                stdout=e.stdout[-500:] if e.stdout else ""
            )
            raise RuntimeError(f"Shaka Packager failed: {e.stderr[-500:]}")
        except subprocess.TimeoutExpired:
            logger.error("packaging_timeout")
            raise RuntimeError("Shaka Packager timeout")
        except Exception as e:
            logger.error("packaging_error", error=str(e))
            raise
    
    def _build_packager_command(
        self, 
        video_files: Dict[str, Path], 
        audio_file: Path,
        key_id_hex: str,
        encryption_key_hex: str
    ) -> List[str]:
        """
        Build Shaka Packager command for CMAF output.
        
        Args:
            video_files: Dictionary of resolution to video file path
            audio_file: Path to audio file
            key_id_hex: Encryption key ID (hex)
            encryption_key_hex: Encryption key (hex)
            
        Returns:
            Command list for subprocess execution
        """
        cmd = ["packager"]
        
        # Add video streams (sorted by resolution descending for consistent ordering)
        for resolution in sorted(video_files.keys(), key=lambda x: int(x), reverse=True):
            video_path = video_files[resolution]
            output_dir = f"video_{resolution}"
            
            # Create output subdirectory
            (self.cmaf_dir / output_dir).mkdir(exist_ok=True)
            
            stream_descriptor = (
                f"in={video_path},"
                f"stream=video,"
                f"init_segment={self.cmaf_dir}/{output_dir}/init.mp4,"
                f"segment_template={self.cmaf_dir}/{output_dir}/$Number$.m4s,"
                f"playlist_name={output_dir}/playlist.m3u8,"
                f"iframe_playlist_name={output_dir}/iframe.m3u8"
            )
            cmd.append(stream_descriptor)
        
        # Add audio stream (shared across all variants)
        audio_output_dir = "audio"
        (self.cmaf_dir / audio_output_dir).mkdir(exist_ok=True)
        
        audio_descriptor = (
            f"in={audio_file},"
            f"stream=audio,"
            f"init_segment={self.cmaf_dir}/{audio_output_dir}/init.mp4,"
            f"segment_template={self.cmaf_dir}/{audio_output_dir}/$Number$.m4s,"
            f"playlist_name={audio_output_dir}/playlist.m3u8,"
            f"hls_group_id=audio,"
            f"hls_name=English"
        )
        cmd.append(audio_descriptor)
        
        # Global options
        cmd.extend([
            # HLS output
            "--hls_master_playlist_output", str(self.cmaf_dir / "master.m3u8"),
            # DASH output
            "--mpd_output", str(self.cmaf_dir / "manifest.mpd"),
            # Segment duration
            "--segment_duration", str(SEGMENT_DURATION_SECONDS),
            # Fragment duration (should match or be smaller than segment duration)
            "--fragment_duration", str(FRAGMENT_DURATION_SECONDS),
            # Generate CMAF-compatible segments
            "--generate_static_live_mpd",
            # Encryption settings (AES-128 with cbcs for CMAF compatibility)
            "--enable_raw_key_encryption",
            "--keys", f"key_id={key_id_hex}:key={encryption_key_hex}",
            "--protection_scheme", PROTECTION_SCHEME,
            # HLS encryption settings
            "--hls_key_uri", "encryption.key",
        ])
        
        return cmd
