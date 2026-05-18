"""Локальная расшифровка аудио (faster-whisper)."""

from __future__ import annotations

from pathlib import Path


class STTError(RuntimeError):
    pass


def transcribe_file(audio_path: Path, model_size: str = "small") -> str:
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise STTError(
            "Установите faster-whisper: pip install faster-whisper"
        ) from e

    if not audio_path.exists():
        raise STTError(f"Файл не найден: {audio_path}")

    print(f"   STT: модель Whisper ({model_size})...", flush=True)
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(
        str(audio_path),
        language="ru",
        vad_filter=True,
    )
    parts = [seg.text.strip() for seg in segments if seg.text.strip()]
    text = " ".join(parts).strip()
    if not text:
        raise STTError("Whisper не распознал речь в файле")
    print(f"   STT: готово ({len(text)} символов)", flush=True)
    return text
