#!/usr/bin/env python3
"""
OZ-pro CRM agent: download call recordings, transcribe via Cursor SDK, post comments.

Usage:
  python main.py              # full run
  python main.py --dry-run    # no CRM writes
  python main.py --transcribe-only path/to/file.mp3
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from src.ai_client import TranscriptionError, transcribe_audio
from src.browser.crm import OzCrmBrowser
from src.db import ProcessedCallsDB

PROJECT_ROOT = Path(__file__).resolve().parent

if sys.platform == "win32":
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def env_bool(name: str, default: bool = False) -> bool:
    v = os.getenv(name, str(default)).strip().lower()
    return v in ("1", "true", "yes", "on")


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")

    parser = argparse.ArgumentParser(description="OZ-pro CRM call agent")
    parser.add_argument("--dry-run", action="store_true", help="Do not post to CRM")
    parser.add_argument(
        "--transcribe-only",
        metavar="AUDIO",
        help="Test Cursor transcription on a local audio file",
    )
    parser.add_argument("--max-deals", type=int, default=None)
    args = parser.parse_args()

    dry_run = args.dry_run or env_bool("DRY_RUN", False)
    downloads = PROJECT_ROOT / "загрузки"
    db = ProcessedCallsDB(PROJECT_ROOT / "data" / "processed.db")

    if args.transcribe_only:
        audio = Path(args.transcribe_only)
        try:
            comment = transcribe_audio(audio, PROJECT_ROOT)
            print(comment)
            return 0
        except TranscriptionError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    email = os.getenv("OZ_EMAIL", "").strip()
    password = os.getenv("OZ_PASSWORD", "").strip()
    if not email or not password:
        print(
            "Set OZ_EMAIL and OZ_PASSWORD in .env (see .env.example)",
            file=sys.stderr,
        )
        return 1

    base_url = os.getenv("OZ_BASE_URL", "https://oz-pro.ru").strip().rstrip("/")
    deals_url = os.getenv("OZ_DEALS_URL", "").strip()
    if not deals_url:
        deals_url = (
            f"{base_url}/crm/deals?funnel=sales"
            "&filters=%7B%22funnel%22:%22sales%22,%22dealState%22:%22active%22"
            ",%22tagsFilterCondition%22:%22contains%22%7D"
        )

    max_deals = args.max_deals or int(os.getenv("MAX_DEALS_PER_RUN", "5"))
    only_last = env_bool("ONLY_LAST_CALL", True)
    headless = env_bool("HEADLESS", False)
    keep_open = env_bool("KEEP_BROWSER_OPEN", dry_run)
    slow_mo = int(os.getenv("BROWSER_SLOW_MO", "0") or "0")
    storage = PROJECT_ROOT / "storage_state.json"

    exit_code = 0
    try:
        with OzCrmBrowser(
            base_url=base_url,
            deals_url=deals_url,
            downloads_dir=downloads,
            headless=headless,
            storage_state_path=storage,
            keep_open=keep_open,
            slow_mo_ms=slow_mo,
        ) as crm:
            exit_code = _run_crm_loop(
                crm, storage, email, password, max_deals, only_last, dry_run, db
            )
    except Exception as e:
        print(f"\nОшибка: {e}", file=sys.stderr)
        exit_code = 1

    if exit_code == 0:
        print(f"\nГотово.")
    return exit_code


def _run_crm_loop(
    crm: OzCrmBrowser,
    storage: Path,
    email: str,
    password: str,
    max_deals: int,
    only_last: bool,
    dry_run: bool,
    db: ProcessedCallsDB,
) -> int:
    processed = 0
    print("=== OZ-pro агент: старт ===", flush=True)
    crm.login(email, password)
    if not storage.exists():
        crm.save_session(storage)
        print("→ Сессия сохранена в storage_state.json", flush=True)

    crm.navigate_to_sales()
    deals = crm.list_deal_rows(limit=max_deals)
    if not deals:
        print("Заявки в списке не найдены. Проверьте фильтры или откройте debug_sales_fail.png")
        return 1

    for idx, deal in enumerate(deals):
        print(f"\n--- Заявка {idx + 1}/{len(deals)}: {deal.deal_key[:60]}...")
        crm.navigate_to_sales()
        crm.open_deal_by_index(idx)
        recordings = crm.find_call_recordings(only_last=only_last)
        if not recordings:
            print("  В ленте нет записей звонков.")
            continue

        for rec in recordings:
            call_hash = hashlib.sha256(rec.call_key.encode()).hexdigest()[:16]
            if db.is_processed(call_hash):
                print(f"  Уже обработано: {rec.label}")
                continue

            print(f"  Скачивание: {rec.label}")
            try:
                audio_path = crm.download_call_audio(rec, suffix=call_hash)
            except Exception as e:
                print(f"  Ошибка скачивания: {e}")
                continue

            print(f"  Расшифровка через Cursor (браузер остаётся открытым): {audio_path.name}")
            try:
                comment = transcribe_audio(audio_path, PROJECT_ROOT)
            except TranscriptionError as e:
                print(f"  Ошибка расшифровки: {e}")
                continue

            print(f"  Комментарий:\n{comment}\n")
            crm.post_comment(comment, dry_run=dry_run)

            if not dry_run:
                db.mark_processed(call_hash, deal.deal_key, str(audio_path), comment)
            processed += 1

            try:
                audio_path.unlink(missing_ok=True)
            except OSError:
                pass

    print(f"\nОбработано звонков: {processed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
