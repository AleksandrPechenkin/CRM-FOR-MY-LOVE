"""Расшифровка (Whisper) + резюме для CRM (Cursor SDK)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from src.stt import STTError, transcribe_file


class TranscriptionError(RuntimeError):
    pass


def _windows_node_dirs() -> list[Path]:
    dirs: list[Path] = []
    for key in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        base = os.environ.get(key)
        if base:
            dirs.append(Path(base) / "nodejs")
    return dirs


def _augment_path(env: dict[str, str]) -> dict[str, str]:
    parts: list[str] = []
    if sys.platform == "win32":
        try:
            import winreg

            reg_paths = (
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                (winreg.HKEY_CURRENT_USER, r"Environment"),
            )
            for hive, subkey in reg_paths:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        val, _ = winreg.QueryValueEx(key, "Path")
                        if val:
                            parts.append(val)
                except OSError:
                    pass
        except ImportError:
            pass
    current = env.get("PATH", env.get("Path", ""))
    if current:
        parts.append(current)
    for node_dir in _windows_node_dirs():
        parts.append(str(node_dir))
    env = env.copy()
    env["PATH"] = os.pathsep.join(dict.fromkeys(p for p in parts if p))
    return env


def _resolve_npx(env: dict[str, str]) -> str:
    override = env.get("NPX_PATH", "").strip().strip('"')
    if override:
        p = Path(override)
        if p.exists():
            return str(p)

    found = shutil.which("npx", path=env.get("PATH"))
    if found:
        return found

    for node_dir in _windows_node_dirs():
        for name in ("npx.cmd", "npx.exe", "npx"):
            candidate = node_dir / name
            if candidate.exists():
                return str(candidate)

    raise TranscriptionError(
        "Node.js/npx not found. Set NPX_PATH in .env or install Node.js"
    )


def _run_node_script(
    project_root: Path,
    script: Path,
    args: list[str],
    env: dict[str, str],
) -> str:
    npx = _resolve_npx(env)
    tsx_cmd = project_root / "node_modules" / ".bin" / "tsx.cmd"
    if tsx_cmd.exists():
        cmd = [str(tsx_cmd), str(script), *args]
    else:
        cmd = [npx, "tsx", str(script), *args]

    proc = subprocess.run(
        cmd,
        cwd=str(project_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise TranscriptionError(
            f"Script failed (exit {proc.returncode}): {err[:2000]}"
        )
    return proc.stdout.strip()


def _parse_comment(stdout: str) -> str:
    for line in reversed(stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
                if isinstance(data, dict) and data.get("comment"):
                    return str(data["comment"]).strip()
            except json.JSONDecodeError:
                pass
    if stdout.strip():
        return stdout.strip()
    raise TranscriptionError("Empty response from summarize script")


def summarize_transcript(transcript: str, project_root: Path) -> str:
    api_key = os.getenv("CURSOR_API_KEY", "").strip()
    if not api_key:
        raise TranscriptionError(
            "CURSOR_API_KEY is not set in .env"
        )

    script = project_root / "src" / "ai" / "summarize.ts"
    if not script.exists():
        raise TranscriptionError(f"Missing {script}")

    env = _augment_path(os.environ.copy())

    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        suffix=".txt",
        delete=False,
        dir=project_root / "загрузки",
    ) as tmp:
        tmp.write(transcript)
        tmp_path = tmp.name

    try:
        print("   Cursor: краткий комментарий по расшифровке...", flush=True)
        stdout = _run_node_script(project_root, script, [tmp_path], env)
        return _parse_comment(stdout)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def transcribe_audio(audio_path: Path, project_root: Path) -> str:
    """
    1) Whisper — расшифровка MP3 локально
    2) Cursor SDK — краткий комментарий для CRM
    """
    if not audio_path.exists():
        raise TranscriptionError(f"Audio file not found: {audio_path}")

    if not (project_root / "node_modules").exists():
        raise TranscriptionError("Run: npm install")

    model = os.getenv("WHISPER_MODEL", "small").strip()
    print(f"==> Shag 1/2: rasshifrovka {audio_path.name}", flush=True)
    try:
        transcript = transcribe_file(audio_path, model_size=model)
    except STTError as e:
        raise TranscriptionError(str(e)) from e

    print("--- Tekst rasshifrovki (nachalo) ---", flush=True)
    preview = transcript[:500] + ("..." if len(transcript) > 500 else "")
    print(preview, flush=True)
    print("---", flush=True)

    print(f"==> Shag 2/2: kommentariy cherez Cursor", flush=True)
    return summarize_transcript(transcript, project_root)
