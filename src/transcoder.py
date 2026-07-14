"""Video transcoding using FFmpeg."""

import subprocess
from typing import Dict, Tuple
from pathlib import Path
import structlog

from config import (
    VIDEO_RESOLUTIONS,
    AUDIO_BITRATE,
    AUDIO_SAMPLE_RATE,
    AUDIO_CHANNELS,
    GOP_SIZE_24FPS,
    FRAGMENT_DURATION_MICROSECONDS,
    VIDEO_TRANSCODE_TIMEOUT,
    AUDIO_TRANSCODE_TIMEOUT
)

logger = structlog.get_logger()


class Transcoder:
    """Handles video transcoding to fragmented MP4 using FFmpeg."""
    
    def __init__(self, work_dir: Path):
        """
        Initialize transcoder with working directory.
        
        Args:
            work_dir: Working directory for transcoding outputs
        """
        self.work_dir = work_dir
        self.outputs_dir = work_dir / "outputs"
        self.outputs_dir.mkdir(exist_ok=True)
    
    def _get_input_resolution(self, input_file: Path) -> int:
        """
        Get input video height using ffprobe.
        
        Args:
            input_file: Input video file path
            
        Returns:
            Video height in pixels
            
        Raises:
            RuntimeError: If ffprobe fails
        """
        cmd = [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=height",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(input_file)
        ]
        
        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=30
            )
            height = int(result.stdout.strip())
            logger.info("detected_input_resolution", height=height, file=str(input_file))
            return height
        except (subprocess.CalledProcessError, ValueError) as e:
            logger.error("resolution_detection_failed", error=str(e))
            # Default to 1080p if detection fails (process all resolutions)
            return 1080
    
    def transcode_all(self, input_file: Path) -> Tuple[Dict[str, Path], Path]:
        """
        Transcode input video to fragmented MP4 files for CMAF packaging.
        
        Produces:
        - Video-only fMP4 files for each resolution (keyframe-aligned)
        - Single audio-only fMP4 file (shared across all variants)
        
        Adaptive resolution selection (no upscaling):
        - Input >= 1080p: Encode 1080p, 720p, 480p, 360p
        - Input >= 720p: Encode 720p, 480p, 360p
        - Input >= 480p: Encode 480p, 360p
        - Input < 480p: Encode 360p only
        
        Args:
            input_file: Path to input video file
            
        Returns:
            Tuple of (video_files dict mapping resolution to path, audio_file path)
            
        Raises:
            RuntimeError: If transcoding fails
        """
        # Detect input resolution
        input_height = self._get_input_resolution(input_file)
        
        # Filter resolutions - only encode at or below input resolution (no upscaling)
        selected_resolutions = {}
        for res_key, res_config in VIDEO_RESOLUTIONS.items():
            if res_config.height <= input_height:
                selected_resolutions[res_key] = res_config
        
        # Ensure we have at least 360p (minimum quality)
        if not selected_resolutions:
            selected_resolutions["360"] = VIDEO_RESOLUTIONS["360"]
        
        logger.info(
            "selected_resolutions",
            input_height=input_height,
            resolutions=[f"{k}p" for k in selected_resolutions.keys()]
        )
        
        video_files = {}
        
        # Transcode video streams (no audio)
        for resolution_key, resolution_config in selected_resolutions.items():
            output_path = self._transcode_video(input_file, resolution_key, resolution_config)
            video_files[resolution_key] = output_path
        
        # Transcode single shared audio stream
        audio_file = self._transcode_audio(input_file)
        
        return video_files, audio_file
    
    def _transcode_video(self, input_file: Path, resolution: str, params) -> Path:
        """
        Transcode video to fragmented MP4 (video-only, keyframe-aligned).
        
        Args:
            input_file: Input video file path
            resolution: Resolution identifier (e.g., "1080", "720")
            params: Resolution configuration with width, height, bitrate
            
        Returns:
            Path to transcoded video file
            
        Raises:
            RuntimeError: If transcoding fails
        """
        output_file = self.outputs_dir / f"video_{resolution}.mp4"
        
        logger.info(
            "transcoding_video",
            resolution=resolution,
            input=str(input_file),
            output=str(output_file)
        )
        
        cmd = [
            "ffmpeg",
            "-i", str(input_file),
            # Video codec settings
            "-c:v", "libx264",
            "-preset", "medium",
            "-profile:v", "high",
            "-level:v", "4.1",
            # Scaling with exact dimensions
            "-vf", f"scale={params.width}:{params.height}:force_original_aspect_ratio=decrease,pad={params.width}:{params.height}:-1:-1:black",
            # Bitrate control
            "-b:v", params.bitrate,
            "-maxrate", params.bitrate,
            "-bufsize", str(int(params.bitrate.replace("k", "")) * 2) + "k",
            # GOP settings for keyframe alignment (critical for CMAF)
            "-g", str(GOP_SIZE_24FPS),
            "-keyint_min", str(GOP_SIZE_24FPS),
            "-sc_threshold", "0",  # Disable scene cut detection for consistent GOPs
            # No audio in video stream
            "-an",
            # Fragmented MP4 output
            "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
            "-frag_duration", str(FRAGMENT_DURATION_MICROSECONDS),
            "-y",
            str(output_file)
        ]
        
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=VIDEO_TRANSCODE_TIMEOUT
            )
            
            if not output_file.exists():
                raise RuntimeError(f"FFmpeg completed but output file not found: {output_file}")
            
            file_size = output_file.stat().st_size
            logger.info(
                "video_transcoding_complete",
                resolution=resolution,
                output_file=str(output_file),
                size_mb=round(file_size / (1024 * 1024), 2)
            )
            
            return output_file
            
        except subprocess.CalledProcessError as e:
            logger.error(
                "video_transcoding_failed",
                resolution=resolution,
                error=e.stderr[-1000:] if e.stderr else "",  # Last 1000 chars
                returncode=e.returncode
            )
            raise RuntimeError(f"FFmpeg video transcode failed for {resolution}: {e.stderr[-500:]}")
        except subprocess.TimeoutExpired:
            logger.error("video_transcoding_timeout", resolution=resolution)
            raise RuntimeError(f"FFmpeg video timeout for {resolution}")
        except Exception as e:
            logger.error("video_transcoding_error", resolution=resolution, error=str(e))
            raise
    
    def _transcode_audio(self, input_file: Path) -> Path:
        """
        Transcode audio to fragmented MP4 (audio-only, shared across variants).
        
        Args:
            input_file: Input video file path
            
        Returns:
            Path to transcoded audio file
            
        Raises:
            RuntimeError: If transcoding fails
        """
        output_file = self.outputs_dir / "audio.mp4"
        
        logger.info(
            "transcoding_audio",
            input=str(input_file),
            output=str(output_file)
        )
        
        cmd = [
            "ffmpeg",
            "-i", str(input_file),
            # No video
            "-vn",
            # Audio codec settings
            "-c:a", "aac",
            "-b:a", AUDIO_BITRATE,
            "-ar", AUDIO_SAMPLE_RATE,
            "-ac", AUDIO_CHANNELS,
            # Fragmented MP4 output
            "-movflags", "+frag_keyframe+empty_moov+default_base_moof",
            "-frag_duration", str(FRAGMENT_DURATION_MICROSECONDS),
            "-y",
            str(output_file)
        ]
        
        try:
            subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=AUDIO_TRANSCODE_TIMEOUT
            )
            
            if not output_file.exists():
                raise RuntimeError(f"FFmpeg completed but audio file not found: {output_file}")
            
            file_size = output_file.stat().st_size
            logger.info(
                "audio_transcoding_complete",
                output_file=str(output_file),
                size_mb=round(file_size / (1024 * 1024), 2)
            )
            
            return output_file
            
        except subprocess.CalledProcessError as e:
            logger.error(
                "audio_transcoding_failed",
                error=e.stderr[-1000:] if e.stderr else "",
                returncode=e.returncode
            )
            raise RuntimeError(f"FFmpeg audio transcode failed: {e.stderr[-500:]}")
        except subprocess.TimeoutExpired:
            logger.error("audio_transcoding_timeout")
            raise RuntimeError("FFmpeg audio timeout")
        except Exception as e:
            logger.error("audio_transcoding_error", error=str(e))
            raise
