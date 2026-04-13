"""Audio preview generator -- extracts metadata and waveform via pydub."""

import logging
import os
import struct
import tempfile

from pydub import AudioSegment

from workers.preview.base import PreviewResult

logger = logging.getLogger(__name__)

WAVEFORM_POINTS = 200  # Number of amplitude samples in the waveform


def generate_audio_preview(file_bytes: bytes, file_id: str) -> PreviewResult:
    """Extract audio metadata and a simplified waveform.

    Args:
        file_bytes: Raw audio bytes (MP3/WAV) downloaded from storage.
        file_id: Unique identifier for logging context.

    Returns:
        PreviewResult with preview_type="audio" and metadata dict.
    """
    tmp_path = None
    try:
        # pydub requires a file path for reliable format detection
        with tempfile.NamedTemporaryFile(delete=False, suffix=".audio") as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        audio = AudioSegment.from_file(tmp_path)

        duration_ms = len(audio)
        duration_seconds = round(duration_ms / 1000.0, 2)
        channels = audio.channels
        sample_rate = audio.frame_rate
        sample_width = audio.sample_width  # bytes per sample

        # Estimate bitrate (bits per second)
        if duration_seconds > 0:
            bitrate = int((len(file_bytes) * 8) / duration_seconds)
        else:
            bitrate = 0

        # Generate simplified waveform: downsample raw samples to WAVEFORM_POINTS
        waveform = _generate_waveform(audio)

        logger.info(
            "Audio preview generated: file_id=%s duration=%.2fs channels=%d sample_rate=%d",
            file_id,
            duration_seconds,
            channels,
            sample_rate,
        )

        return PreviewResult(
            preview_type="audio",
            content={
                "duration_seconds": duration_seconds,
                "bitrate": bitrate,
                "channels": channels,
                "sample_rate": sample_rate,
                "sample_width": sample_width,
                "waveform": waveform,
            },
        )

    except Exception as exc:
        logger.error("Audio preview failed (file_id=%s): %s", file_id, exc)
        raise ValueError(f"Cannot process audio: {exc}") from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _generate_waveform(audio: AudioSegment) -> list[float]:
    """Downsample audio to WAVEFORM_POINTS amplitude values normalized to 0-1.

    Args:
        audio: A pydub AudioSegment.

    Returns:
        List of float amplitude values between 0.0 and 1.0.
    """
    # Convert to mono for simpler processing
    mono = audio.set_channels(1)
    raw = mono.raw_data
    sample_width = mono.sample_width

    # Determine struct format based on sample width
    if sample_width == 1:
        fmt = "b"
        max_val = 128.0
    elif sample_width == 2:
        fmt = "h"
        max_val = 32768.0
    elif sample_width == 4:
        fmt = "i"
        max_val = 2147483648.0
    else:
        # Unsupported sample width -- return flat waveform
        return [0.0] * WAVEFORM_POINTS

    num_samples = len(raw) // sample_width
    if num_samples == 0:
        return [0.0] * WAVEFORM_POINTS

    # Unpack all samples (little-endian for multi-byte types)
    endian = "<" if sample_width > 1 else ""
    samples = struct.unpack(f"{endian}{num_samples}{fmt}", raw[: num_samples * sample_width])

    # Downsample by chunking into WAVEFORM_POINTS buckets
    chunk_size = max(1, num_samples // WAVEFORM_POINTS)
    waveform = []
    for i in range(WAVEFORM_POINTS):
        start = i * chunk_size
        end = min(start + chunk_size, num_samples)
        if start >= num_samples:
            waveform.append(0.0)
            continue
        chunk = samples[start:end]
        # RMS amplitude normalized to 0-1
        rms = (sum(s * s for s in chunk) / len(chunk)) ** 0.5
        waveform.append(round(min(rms / max_val, 1.0), 4))

    return waveform
