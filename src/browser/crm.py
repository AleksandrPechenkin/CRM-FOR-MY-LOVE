"""Playwright automation for OZ-pro CRM."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from playwright.sync_api import Page, sync_playwright, Browser, BrowserContext, Playwright


def _log(msg: str) -> None:
    print(msg, flush=True)


@dataclass
class CallRecording:
    call_key: str
    label: str  # e.g. "Исходящий звонок 1:5"


@dataclass
class DealRow:
    deal_key: str
    title: str


class OzCrmBrowser:
    def __init__(
        self,
        base_url: str,
        deals_url: str,
        downloads_dir: Path,
        headless: bool = False,
        storage_state_path: Optional[Path] = None,
        keep_open: bool = False,
        slow_mo_ms: int = 0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.deals_url = deals_url
        self.downloads_dir = downloads_dir
        self.headless = headless
        self.storage_state_path = storage_state_path
        self.keep_open = keep_open
        self.slow_mo_ms = slow_mo_ms
        self._pw: Optional[Playwright] = None
        self._browser: Optional[Browser] = None
        self._context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None

    def __enter__(self) -> "OzCrmBrowser":
        self.downloads_dir.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        launch_opts: dict = {"headless": self.headless}
        if self.slow_mo_ms > 0:
            launch_opts["slow_mo"] = self.slow_mo_ms
        self._browser = self._pw.chromium.launch(**launch_opts)
        ctx_opts: dict = {"accept_downloads": True}
        if self.storage_state_path and self.storage_state_path.exists():
            ctx_opts["storage_state"] = str(self.storage_state_path)
        ctx_opts.setdefault("locale", "ru-RU")
        self._context = self._browser.new_context(**ctx_opts)
        self._context.set_default_timeout(60_000)
        self.page = self._context.new_page()
        return self

    def pause_before_close(self, reason: str = "") -> None:
        if not self.keep_open:
            return
        msg = reason or "Браузер останется открыт, пока вы не нажмёте Enter в этом терминале."
        print(f"\n{msg}")
        try:
            input()
        except (EOFError, KeyboardInterrupt):
            pass

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        if exc_val is not None and self.keep_open:
            assert self.page
            try:
                shot = self.downloads_dir.parent / "debug_error.png"
                self.page.screenshot(path=str(shot), full_page=True)
                print(f"Скрин ошибки: {shot}")
            except Exception:
                pass
        self.pause_before_close()
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._pw:
            self._pw.stop()

    def save_session(self, path: Path) -> None:
        if self._context:
            self._context.storage_state(path=str(path))

    def login(self, email: str, password: str) -> None:
        """Вход или использование сохранённой сессии."""
        assert self.page
        _log("→ Проверка: можно ли открыть «Продажи» без повторного входа…")
        self._open_deals_url()
        if self._wait_for_sales_page(timeout_ms=20_000, label="CRM"):
            _log("✓ Сессия активна, «Продажи» открыты")
            return

        url = self.page.url.lower()
        if "sign-in" not in url and "/auth/" not in url:
            _log("→ Переключение ERP → CRM…")
            self._switch_to_crm_module()
            self._open_deals_url()
            if self._wait_for_sales_page(timeout_ms=25_000, label="CRM после переключения"):
                _log("✓ «Продажи» открыты")
                return

        _log("→ Вход по логину и паролю…")
        self._login_form(email, password)
        _log(f"✓ Вход выполнен: {self.page.url[:80]}…")
        self._switch_to_crm_module()
        self._open_deals_url()
        if not self._wait_for_sales_page(timeout_ms=60_000, label="Продажи после входа"):
            shot = self.downloads_dir.parent / "debug_after_login.png"
            self.page.screenshot(path=str(shot), full_page=True)
            raise RuntimeError(
                f"После входа «Продажи» не загрузились. Скрин: {shot}\nURL: {self.page.url}"
            )
        _log("✓ Раздел «Продажи» загружен")

    def _open_deals_url(self) -> None:
        assert self.page
        self.page.goto(self.deals_url, wait_until="domcontentloaded", timeout=90_000)
        self.page.wait_for_timeout(1_500)

    def _login_form(self, email: str, password: str) -> None:
        assert self.page
        p = self.page
        login_url = f"{self.base_url}/auth/sign-in"
        p.goto(login_url, wait_until="domcontentloaded", timeout=60_000)
        email_field = p.get_by_placeholder(re.compile(r"email", re.I)).or_(
            p.locator('input[type="email"]')
        ).first
        email_field.wait_for(state="visible", timeout=15_000)
        email_field.fill(email)
        p.get_by_placeholder(re.compile(r"пароль|password", re.I)).or_(
            p.locator('input[type="password"]')
        ).first.fill(password)
        p.get_by_role("button", name=re.compile(r"войти", re.I)).click()
        try:
            p.wait_for_url(lambda url: "sign-in" not in url.lower(), timeout=45_000)
        except Exception:
            pass
        p.wait_for_timeout(2_000)
        if "sign-in" in p.url.lower():
            raise RuntimeError(
                "Вход не выполнен — проверьте OZ_EMAIL и OZ_PASSWORD в .env"
            )

    def _is_on_sales_page(self) -> bool:
        assert self.page
        p = self.page
        url = p.url.lower()
        if "sign-in" in url or "/auth/" in url:
            return False
        # Каталог ERP тоже имеет поле «Поиск» — не путать с CRM
        if "crm" not in url:
            return False
        if "crm/deals" in url or "funnel=sales" in url:
            if p.locator("tr").filter(has_text=re.compile(r"Заявка", re.I)).count() > 0:
                return True
            if p.get_by_text(re.compile(r"Новая заявка|Клиент квалифицирован")).count() > 0:
                return True
            if p.get_by_role("button", name=re.compile(r"найти", re.I)).count() > 0:
                return True
        return False

    def _wait_for_sales_page(self, timeout_ms: int = 60_000, label: str = "") -> bool:
        assert self.page
        p = self.page
        deadline = timeout_ms / 1000
        elapsed = 0
        tag = label or "Продажи"
        while elapsed < deadline:
            if self._is_on_sales_page():
                return True
            if elapsed % 5 == 0:
                _log(f"   … жду «{tag}» ({elapsed}с) URL: {p.url[:70]}…")
            p.wait_for_timeout(2_000)
            elapsed += 2
        return self._is_on_sales_page()

    def _switch_to_crm_module(self) -> None:
        """After login user may land on ERP catalog — switch module to CRM."""
        assert self.page
        p = self.page
        if "crm" in p.url.lower():
            return
        erp = p.get_by_text("ERP", exact=True).first
        if not erp.is_visible(timeout=5_000):
            return
        erp.click()
        p.wait_for_timeout(500)
        crm_item = p.get_by_text("CRM", exact=True).first
        crm_item.wait_for(state="visible", timeout=10_000)
        crm_item.click()
        p.wait_for_timeout(2_000)

    def navigate_to_sales(self) -> None:
        """Открыть «Продажи» по прямой ссылке."""
        assert self.page
        if "sign-in" in self.page.url.lower():
            raise RuntimeError("Нужен вход. Удалите storage_state.json и запустите снова.")
        _log("→ Переход в «Продажи»…")
        self._switch_to_crm_module()
        self._open_deals_url()
        if not self._wait_for_sales_page(timeout_ms=45_000, label="Продажи"):
            debug = self.downloads_dir.parent / "debug_sales_fail.png"
            self.page.screenshot(path=str(debug), full_page=True)
            raise RuntimeError(
                f"Не удалось открыть «Продажи». Скрин: {debug}\nURL: {self.page.url}"
            )
        _log("→ Переключение на список заявок…")
        self.switch_to_list_view()
        _log("✓ Список «Продажи» готов")

    def _has_list_table(self) -> bool:
        assert self.page
        p = self.page
        return (
            p.locator("table tr").filter(has_text=re.compile(r"Заявка", re.I)).count() > 0
            or p.locator("tr").filter(has_text=re.compile(r"Заявка", re.I)).count() > 0
        )

    def switch_to_list_view(self) -> None:
        """
        Канбан → список: две кнопки справа в шапке «Продажи».
        Слева — канбан (колонки), справа — список (три линии), см. скрин пользователя.
        """
        assert self.page
        p = self.page
        if self._has_list_table():
            _log("   уже режим списка (таблица)")
            return

        _log("   клик: кнопка «список» (3 линии, справа от канбана)…")

        clicked = False

        # 1) Пара из двух icon-кнопок в правой верхней части (рядом с «Продажи»)
        try:
            clicked = p.evaluate(
                """() => {
                const isIconBtn = (b) => {
                  const r = b.getBoundingClientRect();
                  return r.width >= 24 && r.width <= 72 && r.height >= 24 && r.height <= 72
                    && r.top >= 40 && r.top <= 220 && r.left > window.innerWidth * 0.45;
                };
                const parents = document.querySelectorAll('div, section, header, nav');
                for (const parent of parents) {
                  const kids = [...parent.children].filter(
                    el => el.tagName === 'BUTTON' || (el.tagName === 'DIV' && el.querySelector('button'))
                  );
                  let buttons = [];
                  if (kids.length === 2 && kids.every(k => k.tagName === 'BUTTON')) {
                    buttons = kids;
                  } else {
                    buttons = [...parent.querySelectorAll(':scope > button')];
                  }
                  if (buttons.length === 2 && buttons.every(isIconBtn)) {
                    buttons[1].click();
                    return true;
                  }
                }
                const icons = [...document.querySelectorAll('button')].filter(isIconBtn)
                  .sort((a, b) => a.getBoundingClientRect().left - b.getBoundingClientRect().left);
                const pairs = icons.filter((b, i, arr) => {
                  if (i === 0) return false;
                  const prev = arr[i - 1].getBoundingClientRect();
                  const cur = b.getBoundingClientRect();
                  return Math.abs(prev.top - cur.top) < 8 && cur.left - prev.right < 20;
                });
                if (pairs.length > 0) {
                  pairs[pairs.length - 1].click();
                  return true;
                }
                if (icons.length >= 2) {
                  icons[icons.length - 1].click();
                  return true;
                }
                return false;
            }"""
            )
        except Exception as e:
            _log(f"   JS-переключатель: {e}")

        # 2) Playwright: вторая кнопка в группе у заголовка «Продажи»
        if not clicked:
            title = p.get_by_text("Продажи", exact=True).first
            if title.is_visible(timeout=3_000):
                for depth in range(2, 8):
                    try:
                        container = title.locator(f"xpath=ancestor::*[{depth}]")
                        btns = container.locator(":scope > button, :scope button").filter(
                            has=p.locator("svg, img, [class*='icon']")
                        )
                        if btns.count() >= 2:
                            btns.nth(1).click()
                            clicked = True
                            break
                    except Exception:
                        continue

        # 3) Все мелкие кнопки справа сверху — взять правую из пары
        if not clicked:
            icon_buttons: list[tuple[float, object]] = []
            for btn in p.locator("button").all():
                try:
                    if not btn.is_visible():
                        continue
                    bb = btn.bounding_box()
                    if not bb:
                        continue
                    if (
                        bb["width"] <= 72
                        and bb["height"] <= 72
                        and bb["y"] < 220
                        and bb["x"] > 500
                    ):
                        icon_buttons.append((bb["x"], btn))
                except Exception:
                    continue
            icon_buttons.sort(key=lambda t: t[0])
            if len(icon_buttons) >= 2:
                icon_buttons[-1][1].click()
                clicked = True

        p.wait_for_timeout(2_000)

        if self._has_list_table():
            _log("   ✓ режим списка включён")
        elif clicked:
            _log("   ⚠ кнопка нажата, но таблица не видна — проверьте экран")
        else:
            shot = self.downloads_dir.parent / "debug_list_toggle.png"
            p.screenshot(path=str(shot), full_page=True)
            _log(f"   ⚠ не нашли кнопку списка, скрин: {shot}")

    def list_deal_rows(self, limit: int = 10) -> list[DealRow]:
        assert self.page
        p = self.page
        rows: list[DealRow] = []
        _log("→ Поиск заявок в таблице…")
        self.switch_to_list_view()
        p.wait_for_timeout(1_000)
        trs = p.locator("tr").filter(has_text=re.compile(r"Заявка", re.I))
        total = trs.count()
        _log(f"   найдено строк с «Заявка»: {total}")
        count = min(total, limit)
        for i in range(count):
            tr = trs.nth(i)
            text = tr.inner_text(timeout=5_000)
            deal_key = re.sub(r"\s+", " ", text.strip())[:120]
            title = "Заявка"
            rows.append(DealRow(deal_key=deal_key, title=title))
        return rows

    def open_deal_by_index(self, index: int = 0) -> None:
        assert self.page
        tr = self.page.locator("tr").filter(has_text=re.compile(r"Заявка", re.I)).nth(index)
        tr.click()
        self.page.wait_for_load_state("networkidle", timeout=60_000)
        self.page.wait_for_timeout(1000)

    def find_call_recordings(self, only_last: bool = True) -> list[CallRecording]:
        assert self.page
        p = self.page
        recordings: list[CallRecording] = []
        blocks = p.locator("text=/Исходящий звонок|Входящий звонок/").all()
        for block in blocks:
            try:
                label = block.inner_text(timeout=3_000).strip()
                parent = block.locator("xpath=ancestor::*[contains(@class,'')][1]").first
                call_key = f"{label}|{parent.inner_text(timeout=2_000)[:80]}"
                recordings.append(CallRecording(call_key=call_key, label=label))
            except Exception:
                continue
        if only_last and recordings:
            return [recordings[-1]]
        return recordings

    def download_call_audio(self, recording: CallRecording, suffix: str) -> Path:
        assert self.page
        p = self.page
        block = p.get_by_text(recording.label, exact=False).first
        container = block.locator("xpath=ancestor::div[1]").first
        with p.expect_download(timeout=120_000) as dl_info:
            # Download button: second circular button after play
            buttons = container.locator("button")
            if buttons.count() >= 2:
                buttons.nth(1).click()
            else:
                container.locator("button").last.click()
        download = dl_info.value
        ext = Path(download.suggested_filename or "call.mp3").suffix or ".mp3"
        dest = self.downloads_dir / f"call_{suffix}{ext}"
        download.save_as(str(dest))
        return dest

    def post_comment(self, text: str, dry_run: bool = False) -> None:
        assert self.page
        p = self.page
        field = p.get_by_placeholder(re.compile(r"Введите комментарий", re.I)).first
        field.wait_for(state="visible", timeout=15_000)
        if dry_run:
            print(f"[DRY_RUN] Would post comment:\n{text}\n")
            return
        field.fill(text)
        # Send: paper plane button near comment field
        send = field.locator("xpath=following::button[1]").or_(
            p.locator("button").filter(has=p.locator("svg")).last
        )
        if send.first.is_visible(timeout=3_000):
            send.first.click()
        else:
            field.press("Enter")
        p.wait_for_timeout(2000)
