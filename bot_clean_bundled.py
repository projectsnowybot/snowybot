#!/usr/bin/env python3
import asyncio
import base64
import hashlib
import json
import math
import os
import shutil
import signal
import sys
import tempfile
import time
import cffi
import cryptography
from cryptography.fernet import Fernet, InvalidToken
import pwinput

# Enforce software rendering, headless mode, disable GPU/hardware acceleration, and mute audio
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--headless=new "
    "--disable-gpu "
    "--disable-software-rasterizer "
    "--disable-dev-shm-usage "
    "--no-sandbox "
    "--disable-audio-output "
    "--disable-speech-api"
)

from PyQt5.QtCore import QUrl
from PyQt5.QtWidgets import QApplication, QMainWindow
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEnginePage
import qasync

APP_DATA_DIR = os.path.join(os.path.expanduser("~"), ".local", "share", "snowy-bot")
STATE_FILE = os.path.join(APP_DATA_DIR, "bot_state.json")
MASTER_STATE_FILE = os.path.join(APP_DATA_DIR, "bot_master_state.json")
SEED_STATE_NAME = "bot_state.seed.json"
SEED_MASTER_NAME = "bot_master_state.seed.json"
STATE_KEY_ENV = "BOT_STATE_KEY"

trueOriginalBalance = 0.0
startingPocketChange = 0.0
basebet = 0.0
mybaalance = 0.0
currentWagerAmount = 0.0
previousWagerAmount = 0.0
last_placed_bet = 0.0
lowertensbalance_nbalance = 0.0
wobbleFactor = 1.0
fluffy = 2.9
fluffytwo = 6.9
safetyCheckpoint = 0.0
safetyCheckpointtwo = 0.0
bolux = False

last_balance_change_time = float(time.time())
last_observed_balance = 0.0
has_placed_first_bet = False
watchdog_threshold = 5.0
frealie = 0.0

username = ""
password = ""
code_2fa = ""
state_key = ""
logged_in = False

_active_window = None


def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    print(f"[Fatal Uncaught Exception] {exc_type.__name__}: {exc_value}", flush=True)
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


def _resource_path(filename: str) -> str:
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, filename)


def ensure_seed_files() -> None:
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    for seed_name, target_path in [
        (SEED_STATE_NAME, STATE_FILE),
        (SEED_MASTER_NAME, MASTER_STATE_FILE),
    ]:
        seed_path = _resource_path(seed_name)
        if not os.path.exists(target_path) and os.path.exists(seed_path):
            try:
                shutil.copy2(seed_path, target_path)
            except Exception as e:
                print(f"[Warning] Could not seed {target_path}: {e}", flush=True)


def _get_fernet(secret: str | None = None) -> Fernet:
    key_material = secret or state_key or os.environ.get(STATE_KEY_ENV)
    if not key_material:
        raise RuntimeError(
            f"Missing state encryption key. Enter a key at startup or set {STATE_KEY_ENV}."
        )
    digest = hashlib.sha256(key_material.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def save_obfuscated_json(path: str, data: dict, secret: str | None = None) -> None:
    fernet = _get_fernet(secret)
    raw = json.dumps(data, separators=(",", ":")).encode("utf-8")
    token = fernet.encrypt(raw)
    dir_name = os.path.dirname(os.path.abspath(path))
    os.makedirs(dir_name, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_state_", dir=dir_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(token)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise


def load_obfuscated_json(path: str, secret: str | None = None) -> dict | None:
    if not os.path.exists(path):
        return None
    fernet = _get_fernet(secret)
    with open(path, "rb") as fh:
        token = fh.read()
    try:
        raw = fernet.decrypt(token)
    except InvalidToken:
        # Allow reading unencrypted JSON seed/template files if present
        try:
            with open(path, "r", encoding="utf-8") as fh:
                parsed = json.load(fh)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
        raise ValueError(
            f"Failed to unobfuscate/decrypt {path}: invalid key or corrupted file"
        )
    return json.loads(raw.decode("utf-8"))


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            return load_obfuscated_json(STATE_FILE)
        except Exception as e:
            print(f"[Error] Failed to load state file: {e}", flush=True)
    return None


def safe_float(value, default=0.0) -> float:
    default_f = float(default)
    if value is None:
        return default_f
    try:
        parsed = float(value)
        if math.isnan(parsed) or math.isinf(parsed):
            return default_f
        return float(parsed)
    except (ValueError, TypeError):
        return default_f


def save_state():
    bot_state = {
        "mybaalance": round(float(mybaalance), 8),
        "startingPocketChange": round(float(startingPocketChange), 8),
        "basebet": round(float(basebet), 8),
        "currentWagerAmount": round(float(currentWagerAmount), 8),
        "previousWagerAmount": round(float(previousWagerAmount), 8),
        "last_placed_bet": round(float(last_placed_bet), 8),
        "fluffytwo": float(fluffytwo),
        "fluffy": float(fluffy),
        "bolux": bool(bolux),
        "lowertensbalance_nbalance": round(float(lowertensbalance_nbalance), 8),
        "wobbleFactor": float(wobbleFactor),
        "safetyCheckpoint": round(float(safetyCheckpoint), 8),
        "safetyCheckpointtwo": round(float(safetyCheckpoint), 8),
        "last_seen_timestamp": float(time.time()),
    }
    try:
        save_obfuscated_json(STATE_FILE, bot_state)
    except Exception as e:
        print(f"[Error] Failed to save state file: {e}", flush=True)


def load_master_state():
    if os.path.exists(MASTER_STATE_FILE):
        try:
            return load_obfuscated_json(MASTER_STATE_FILE)
        except Exception as e:
            print(f"[Error] Failed to load master state file: {e}", flush=True)
    return None


def save_master_state(balance):
    master_state = {"trueOriginalBalance": round(float(balance), 8)}
    try:
        save_obfuscated_json(MASTER_STATE_FILE, master_state)
    except Exception as e:
        print(f"[Error] Failed to save master state file: {e}", flush=True)


async def eval_js(script: str, timeout: float = 2.0):
    if (
        not _active_window
        or not hasattr(_active_window, "browser")
        or not getattr(_active_window, "is_loaded", False)
    ):
        return None

    loop = asyncio.get_running_loop()
    fut = loop.create_future()

    def callback(res):
        if not fut.done():
            fut.set_result(res)

    _active_window.browser.page().runJavaScript(script, callback)
    try:
        return await asyncio.wait_for(fut, timeout=float(timeout))
    except asyncio.TimeoutError:
        if not fut.done():
            fut.cancel()
        return None


async def get_balance() -> float:
    fallback_bal = float(mybaalance)
    js_fetch_dom = """
    (function() {
        var bElem = document.getElementById('pct_balance');
        if (!bElem) { return JSON.stringify({error: 'DOM_NOT_READY'}); }
        var bal = (bElem.value !== undefined && bElem.value !== "") ? bElem.value : (bElem.textContent || '0');
        return JSON.stringify({balance: String(bal)});
    })();
    """
    res_json = await eval_js(js_fetch_dom, timeout=2.0)
    if not res_json:
        return round(fallback_bal, 8)
    try:
        data = json.loads(res_json)
        if not isinstance(data, dict) or data.get("error") == "DOM_NOT_READY":
            return round(fallback_bal, 8)
        cleaned = str(data.get("balance", fallback_bal)).replace(",", "").strip()
        parsed = safe_float(cleaned, fallback_bal)
        return round(float(parsed), 8)
    except Exception as e:
        print(f"[Debug] Get balance parse error: {e} | Raw JSON: {res_json}", flush=True)
        return round(fallback_bal, 8)


async def calculate_next_progression_step(incoming_wager: float) -> float:
    global mybaalance, currentWagerAmount, wobbleFactor, startingPocketChange, basebet
    global lowertensbalance_nbalance, safetyCheckpoint, bolux

    currentWagerAmount = float(incoming_wager)
    mybaalance = float(await get_balance())

    ten_peanuts_val = round(float(basebet) * 10.0, 8)
    sevens = round(float(basebet) * 6.9, 8)
    eights = round(float(basebet) * 7.9, 8)
    lowerteen = (math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val

    if mybaalance >= (safetyCheckpoint + (ten_peanuts_val * wobbleFactor)):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = 1.0
        bolux = False
        lowertensbalance_nbalance = float(lowerteen)
        safetyCheckpoint = float(lowerteen)
    if (mybaalance > (lowerteen + sevens)) and (mybaalance < (lowerteen + eights)) and (mybaalance < lowertensbalance_nbalance) and (not bolux):
        print("[Branch] UP -> double", flush=True)
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        lowertensbalance_nbalance = float(mybaalance)
        bolux = True
    if (mybaalance > (lowerteen + sevens)) and (mybaalance < (lowerteen + eights)) and (mybaalance < lowertensbalance_nbalance) and bolux:
        print("[Branch] UP -> double", flush=True)
        wobbleFactor = 0.0
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        lowertensbalance_nbalance = float(mybaalance)
    if (mybaalance > (lowerteen + sevens)) and (mybaalance < (lowerteen + eights)) and (mybaalance > lowertensbalance_nbalance):
        print("[Branch] UP -> double", flush=True)
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        lowertensbalance_nbalance = float(mybaalance)

    currentWagerAmount = round(currentWagerAmount, 8)
    return float(currentWagerAmount)


def log_bet_info(bet_amount, current_balance, total_profit):
    print(
        f"Bet: {float(bet_amount):.8f} | Balance: {float(current_balance):.8f} | Total Profit: {float(total_profit):+.8f}",
        flush=True,
    )


class SnowyBotWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        global _active_window
        _active_window = self

        self.setWindowTitle("Snowy Bot - Headless")
        self.resize(1024, 768)

        self.login_fail_count = 0
        self._active_task = None
        self.is_loaded = False

        self._create_browser_once()
        self._schedule_task(self.start_full_login_sequence(wipe_data=True))

    def _create_browser_once(self):
        unique_id = f"{os.getpid()}_{int(time.time() * 1000)}"
        profile_name = f"SnowyProfile_{unique_id}"
        profile_dir = os.path.join(tempfile.gettempdir(), profile_name)
        os.makedirs(profile_dir, exist_ok=True)

        self.profile = QWebEngineProfile(profile_name, self)
        self.profile.setPersistentStoragePath(profile_dir)
        self.profile.setCachePath(profile_dir)

        ua_string = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            if sys.platform == "win32"
            else "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.profile.setHttpUserAgent(ua_string)

        self.web_page = QWebEnginePage(self.profile, self)
        self.browser = QWebEngineView(self)
        self.browser.setPage(self.web_page)
        self.web_page.loadFinished.connect(self._handle_load_finished)
        self.setCentralWidget(self.browser)

    def _schedule_task(self, coro):
        current = asyncio.current_task()
        if (
            self._active_task is not None
            and not self._active_task.done()
            and self._active_task is not current
        ):
            self._active_task.cancel()
        self._active_task = asyncio.create_task(coro)
        return self._active_task

    def wipe_browser_data(self):
        print("[System] Wiping browser cache, cookies, and site data...", flush=True)
        self.is_loaded = False
        if hasattr(self, "profile") and self.profile is not None:
            self.profile.clearHttpCache()
            self.profile.clearAllVisitedLinks()
            self.profile.cookieStore().deleteAllCookies()

    def _handle_load_finished(self, ok):
        self.is_loaded = bool(ok)
        if ok:
            print("[Watchdog] Webview successfully finished loading page content.", flush=True)
        else:
            print("[Connection Warning] Page load/connection error (loadFinished=False).", flush=True)

    async def wait_until_page_loaded(
        self,
        interval: float = 3.0,
        label: str = "Watchdog",
        max_wait_before_reload: float = 3.0,
    ):
        elapsed = 0.0
        while True:
            await asyncio.sleep(float(interval))
            elapsed += float(interval)
            if getattr(self, "is_loaded", False):
                print(f"[{label}] Page loaded after {elapsed:.0f}s.", flush=True)
                return
            if elapsed >= float(max_wait_before_reload):
                print(
                    f"[{label}] Page still not loaded (pageload=false after {elapsed:.0f}s). "
                    f"Refreshing and checking again every {interval:.0f}s...",
                    flush=True,
                )
                elapsed = 0.0
                self.is_loaded = False
                self.browser.reload()

    async def start_full_login_sequence(self, wipe_data=True):
        global logged_in, has_placed_first_bet
        logged_in = False
        has_placed_first_bet = False

        if wipe_data:
            self.wipe_browser_data()
            self.browser.setUrl(QUrl("about:blank"))
            await asyncio.sleep(1.0)

        print("[System] Navigating to just-dice.com (headless)...", flush=True)
        self.is_loaded = False
        self.browser.setUrl(QUrl("https://just-dice.com"))

        print("[System] Waiting 10 seconds for initial page load, scripts, and WebSocket engine...", flush=True)
        await asyncio.sleep(10.0)
        await self.open_account_tab()

    async def open_account_tab(self):
        print("[System] Dismissing modals and locating Account/Login interface...", flush=True)
        js_nav = """
        (function() {
            var closeBtn = document.querySelector('a.fancybox-item.fancybox-close');
            if (closeBtn && typeof closeBtn.click === 'function') { closeBtn.click(); }

            if (document.getElementById('myuser')) { return 'ALREADY_VISIBLE'; }

            var link = document.querySelector('.tabs a[href="#account"]');
            if (!link) {
                var tabContainers = document.getElementsByClassName("tabs");
                for (var i = 0; i < tabContainers.length; i++) {
                    var anchors = tabContainers[i].querySelectorAll("a");
                    for (var j = 0; j < anchors.length; j++) {
                        var a = anchors[j];
                        var href = (a.getAttribute("href") || "").trim().toLowerCase();
                        var txt = (a.innerText || a.textContent || "").trim().toLowerCase();
                        if (href === "#account" || txt === "account") {
                            link = a;
                            break;
                        }
                    }
                    if (link) break;
                }
            }

            if (link && typeof link.click === 'function') {
                link.click();
                return 'CLICKED_TABS_ACCOUNT';
            }
            return 'NOT_FOUND';
        })();
        """
        status = await eval_js(js_nav, timeout=5.0)
        print(f"[System] Account tab navigation result: {status}", flush=True)
        print("[System] Waiting 5 seconds for account tab and login input fields...", flush=True)
        await asyncio.sleep(5.0)
        await self.submit_login_credentials()

    async def submit_login_credentials(self):
        print("[System] Submitting authentication payload to DOM...", flush=True)

        u_js = json.dumps(username)
        p_js = json.dumps(password)
        tfa_js = json.dumps(code_2fa.strip() if code_2fa else "")

        js_login = f"""
        (function() {{
            var closeBtn = document.querySelector('a.fancybox-item.fancybox-close');
            if (closeBtn && typeof closeBtn.click === 'function') {{ closeBtn.click(); }}

            var uEl = document.getElementById('myuser');
            var pEl = document.getElementById('mypass');
            var cEl = document.getElementById('mycode');
            var okEl = document.getElementById('myok');

            if (!uEl || !pEl || !okEl) {{
                var link = document.querySelector('.tabs a[href="#account"]');
                if (!link) {{
                    var tabContainers = document.getElementsByClassName("tabs");
                    for (var i = 0; i < tabContainers.length; i++) {{
                        var anchors = tabContainers[i].querySelectorAll("a");
                        for (var j = 0; j < anchors.length; j++) {{
                            var a = anchors[j];
                            var href = (a.getAttribute("href") || "").trim().toLowerCase();
                            var txt = (a.innerText || a.textContent || "").trim().toLowerCase();
                            if (href === "#account" || txt === "account") {{
                                link = a;
                                break;
                            }}
                        }}
                        if (link) break;
                    }}
                }}
                if (link && typeof link.click === 'function') {{
                    link.click();
                }}
                return 'MISSING_FIELDS';
            }}

            uEl.value = {u_js};
            uEl.dispatchEvent(new Event('input', {{ bubbles: true }}));
            uEl.dispatchEvent(new Event('change', {{ bubbles: true }}));

            pEl.value = {p_js};
            pEl.dispatchEvent(new Event('input', {{ bubbles: true }}));
            pEl.dispatchEvent(new Event('change', {{ bubbles: true }}));

            var tfa = {tfa_js};
            if (cEl && tfa !== "") {{
                cEl.value = tfa;
                cEl.dispatchEvent(new Event('input', {{ bubbles: true }}));
                cEl.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}

            okEl.click();
            return 'SUBMITTED';
        }})();
        """
        status = await eval_js(js_login, timeout=3.0)
        print(f"[System] Credentials action: {status}", flush=True)

        if status == "MISSING_FIELDS":
            self.login_fail_count += 1
            if self.login_fail_count >= 2:
                print("[System] Form elements still missing. Reloading webview and waiting 10 seconds...", flush=True)
                self.login_fail_count = 0
                self.is_loaded = False
                self.browser.reload()
                await asyncio.sleep(10.0)
                await self.open_account_tab()
            else:
                print(
                    f"[System] Form elements not ready yet (Attempt {self.login_fail_count}/2). "
                    f"Retrying submission in 5 seconds...",
                    flush=True,
                )
                await asyncio.sleep(5.0)
                await self.submit_login_credentials()
        else:
            self.login_fail_count = 0
            print("[System] Waiting 10 seconds for post-login stabilization...", flush=True)
            await asyncio.sleep(10.0)
            await self.init_bot_state()

    async def init_bot_state(self):
        global trueOriginalBalance, startingPocketChange, basebet
        global mybaalance, currentWagerAmount, previousWagerAmount, last_placed_bet
        global lowertensbalance_nbalance, wobbleFactor, safetyCheckpoint, safetyCheckpointtwo
        global last_observed_balance, last_balance_change_time, logged_in
        global watchdog_threshold, has_placed_first_bet, fluffy, fluffytwo, frealie, bolux

        ensure_seed_files()

        max_balance_retries = 6
        balance_retries = 0
        current_bal = 0.0

        while True:
            current_bal = float(await get_balance())
            if current_bal > 0.0 or logged_in:
                break

            balance_retries += 1
            if balance_retries >= max_balance_retries:
                print(
                    f"[Connection Notice] Balance still {current_bal:.8f} after {max_balance_retries} checks. "
                    f"Reloading page and waiting 10s...",
                    flush=True,
                )
                self.is_loaded = False
                self.browser.reload()
                await asyncio.sleep(10.0)
                balance_retries = 0
                continue

            print(
                f"[System] Balance read {current_bal:.8f} (attempt {balance_retries}/{max_balance_retries}); "
                f"re-checking in 5s...",
                flush=True,
            )
            await asyncio.sleep(5.0)

        master_state = load_master_state()
        if master_state and "trueOriginalBalance" in master_state and float(master_state["trueOriginalBalance"]) > 0.0:
            trueOriginalBalance = float(master_state["trueOriginalBalance"])
        else:
            trueOriginalBalance = current_bal
            save_master_state(trueOriginalBalance)

        savedState = load_state()

        mybaalance = current_bal
        startingPocketChange = (
            float(savedState["startingPocketChange"])
            if (savedState and "startingPocketChange" in savedState and savedState["startingPocketChange"] > 0.0)
            else current_bal
        )

        calculated_tiny = round(startingPocketChange / 144000, 8)
        basebet = float(savedState.get("basebet", calculated_tiny)) if (savedState and savedState.get("basebet", 0.0) > 0.0) else calculated_tiny

        currentWagerAmount = (
            float(savedState.get("currentWagerAmount", basebet)) if (savedState and savedState.get("currentWagerAmount", 0.0) > 0.0) else basebet
        )
        previousWagerAmount = (
            float(savedState.get("previousWagerAmount", currentWagerAmount)) if savedState else currentWagerAmount
        )
        last_placed_bet = (
            float(savedState.get("last_placed_bet", previousWagerAmount)) if savedState else previousWagerAmount
        )
        bolux = bool(savedState.get("bolux", False)) if savedState else False

        ten_peanuts_val = round(basebet * 10.0, 8)
        base_floor = (
            math.floor(mybaalance / ten_peanuts_val) * ten_peanuts_val
            if ten_peanuts_val > 0.0
            else mybaalance
        )
        lowertensbalance_nbalance = (
            float(savedState.get("lowertensbalance_nbalance", base_floor)) if savedState else base_floor
        )
        wobbleFactor = float(savedState.get("wobbleFactor", 1.0)) if savedState else 1.0
        fluffytwo = float(savedState.get("fluffytwo", 6.9)) if savedState else 6.9
        fluffy = float(savedState.get("fluffy", 2.9)) if savedState else 2.9
        safetyCheckpoint = float(savedState.get("safetyCheckpoint", base_floor)) if savedState else base_floor
        safetyCheckpointtwo = (
            float(savedState.get("safetyCheckpointtwo", float(base_floor - ten_peanuts_val)))
            if savedState
            else float(base_floor - ten_peanuts_val)
        )

        last_observed_balance = current_bal
        frealie = current_bal
        last_balance_change_time = float(time.time())
        has_placed_first_bet = False
        watchdog_threshold = 5.0
        logged_in = True

        total_profit_init = mybaalance - trueOriginalBalance
        print(
            f"[System] Login verified! Balance: {mybaalance:.8f} | Master Original: {trueOriginalBalance:.8f} "
            f"| Total Profit: {total_profit_init:+.8f}",
            flush=True,
        )
        print("[Watchdog] Watchdog (5.0s) stays inactive until the first bet is placed.", flush=True)
        await asyncio.sleep(10.0)
        await self.run_betting_engine()

    async def reload_and_wait_10s(self, reason: str = "Balance unavailable"):
        global last_balance_change_time, last_observed_balance
        print(f"[System] {reason}. Refreshing page and waiting 10 seconds...", flush=True)
        self.is_loaded = False
        last_balance_change_time = float(time.time())
        last_observed_balance = mybaalance
        self.browser.reload()
        await asyncio.sleep(10.0)

    async def run_betting_engine(self):
        global logged_in, mybaalance, last_observed_balance, last_balance_change_time
        global previousWagerAmount, last_placed_bet
        global trueOriginalBalance, startingPocketChange, currentWagerAmount
        global watchdog_threshold, has_placed_first_bet, frealie

        zero_balance_streak = 0

        while logged_in:
            try:
                if not getattr(self, "is_loaded", False):
                    last_balance_change_time = float(time.time())
                    await asyncio.sleep(1.0)
                    continue

                latest_bal = float(await get_balance())
                current_time = float(time.time())
                soulp = latest_bal - last_observed_balance
                souly = last_observed_balance - latest_bal
                wageredcorrect = (
                    ((soulp - previousWagerAmount) <= 0.00000001) and ((soulp - previousWagerAmount) > -0.00000001)
                ) or (
                    ((souly - previousWagerAmount) <= 0.00000001) and ((souly - previousWagerAmount) > -0.00000001)
                )

                if latest_bal <= 0.0:
                    zero_balance_streak += 1
                    last_balance_change_time = current_time
                    if zero_balance_streak >= 3:
                        zero_balance_streak = 0
                        await self.reload_and_wait_10s(
                            f"Balance still {latest_bal:.8f} (missing or zero)"
                        )
                        continue
                    await asyncio.sleep(1.0)
                    continue

                zero_balance_streak = 0
                mybaalance = latest_bal

                if wageredcorrect:
                    last_balance_change_time = current_time
                    frealie = mybaalance

                if has_placed_first_bet and mybaalance > 0.0:
                    elapsed_stagnation = current_time - last_balance_change_time
                    if elapsed_stagnation >= watchdog_threshold:
                        print(
                            f"[Watchdog] No balance refresh for {elapsed_stagnation:.1f}s "
                            f"(balance={mybaalance:.8f} above zero). Refreshing every 3s until loaded...",
                            flush=True,
                        )
                        await self.trigger_watchdog_refresh()
                        return

                if mybaalance >= (startingPocketChange * 24.0):
                    total_profit = mybaalance - trueOriginalBalance
                    print(
                        f"\n[System] TARGET REACHED ({mybaalance:.8f}). Total Cumulative Profit: {total_profit:+.8f}. "
                        f"Halting execution.",
                        flush=True,
                    )
                    for f_path in [STATE_FILE, MASTER_STATE_FILE]:
                        if os.path.exists(f_path):
                            try:
                                os.remove(f_path)
                            except Exception:
                                pass
                    QApplication.quit()
                    sys.exit()
                    return

                if wageredcorrect or not has_placed_first_bet:
                    computedNextBet = await calculate_next_progression_step(previousWagerAmount)

                    total_profit = mybaalance - trueOriginalBalance
                    log_bet_info(computedNextBet, mybaalance, total_profit)
                    last_observed_balance = float(mybaalance)

                    js_place_betone = """
                    (function() {
                        var bMin = document.getElementById('b_min');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');
                        if (!bMin || !pBet || !aLo) { return 'MISSING_CONTROLS'; }
                        bMin.click();
                        return 'PLACED';
                    })();
                    """
                    js_place_bettwo = f"""
                    (function() {{
                        var bMin = document.getElementById('b_min');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');
                        if (!bMin || !pBet || !aLo) {{ return 'MISSING_CONTROLS'; }}
                        pBet.value = '{computedNextBet:.8f}';
                        return 'PLACED';
                    }})();
                    """
                    js_place_betfour = """
                    (function() {
                        var bMin = document.getElementById('b_min');
                        var pChance = document.getElementById('pct_chance');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');
                        if (!bMin || !pBet || !aLo) { return 'MISSING_CONTROLS'; }
                        if (pChance) { pChance.value = '49.5'; }
                        return 'PLACED';
                    })();
                    """
                    js_place_betthree = """
                    (function() {
                        var bMin = document.getElementById('b_min');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');
                        if (!bMin || !pBet || !aLo) { return 'MISSING_CONTROLS'; }
                        aLo.click();
                        return 'PLACED';
                    })();
                    """

                    place_statusone = await eval_js(js_place_betone, timeout=2.0)
                    place_statustwo = None
                    place_statusfour = None
                    place_statusthree = None

                    if place_statusone == "PLACED":
                        await asyncio.sleep(0.1)
                        place_statustwo = await eval_js(js_place_bettwo, timeout=2.0)
                    if place_statustwo == "PLACED":
                        await asyncio.sleep(0.1)
                        place_statusfour = await eval_js(js_place_betfour, timeout=2.0)
                    if place_statusfour == "PLACED":
                        await asyncio.sleep(0.1)
                        place_statusthree = await eval_js(js_place_betthree, timeout=2.0)

                    if place_statusthree == "PLACED":
                        first_bet_now = not has_placed_first_bet
                        has_placed_first_bet = True
                        last_observed_balance = float(mybaalance)
                        last_placed_bet = float(computedNextBet)
                        previousWagerAmount = float(computedNextBet)
                        save_state()
                        if first_bet_now:
                            last_balance_change_time = float(time.time())
                        watchdog_threshold = 5.0
                    else:
                        last_status = place_statusthree or place_statusfour or place_statustwo or place_statusone
                        print(f"[Warning] Bet controls not ready ({last_status}); will retry.", flush=True)

                await asyncio.sleep(1.0)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[Error] Primary betting engine error: {e}", flush=True)
                await asyncio.sleep(1.0)

    async def refresh_only_sequence(self):
        global logged_in, has_placed_first_bet, last_balance_change_time, last_observed_balance

        has_placed_first_bet = False
        self.is_loaded = False
        last_balance_change_time = float(time.time())
        last_observed_balance = float(mybaalance)

        print("[Watchdog] Reloading page and checking every 3s until loaded...", flush=True)
        self.browser.reload()

        await self.wait_until_page_loaded(interval=3.0, label="Watchdog", max_wait_before_reload=3.0)
        logged_in = True
        await self.run_betting_engine()

    async def trigger_watchdog_refresh(self):
        global logged_in, has_placed_first_bet, watchdog_threshold
        global last_balance_change_time, last_observed_balance

        logged_in = False
        self.is_loaded = False
        has_placed_first_bet = True
        watchdog_threshold = 5.0
        last_balance_change_time = float(time.time())
        last_observed_balance = float(mybaalance)

        self._schedule_task(self.refresh_only_sequence())


def _request_exit(signum=None, frame=None):
    global logged_in
    logged_in = False
    print("\n[System] Interrupted by user (Ctrl+C). Exiting...", flush=True)
    app = QApplication.instance()
    if app is not None:
        app.quit()
        sys.exit()


async def _run_app(app: QApplication):
    SnowyBotWindow()
    quit_future = asyncio.get_running_loop().create_future()

    def on_quit():
        if not quit_future.done():
            quit_future.set_result(None)

    app.aboutToQuit.connect(on_quit)
    try:
        await quit_future
    finally:
        if _active_window is not None and _active_window._active_task is not None:
            if not _active_window._active_task.done():
                _active_window._active_task.cancel()


def main():
    global username, password, code_2fa, state_key
    sys.excepthook = handle_exception
    signal.signal(signal.SIGINT, _request_exit)

    env_key = os.environ.get(STATE_KEY_ENV, "")

    try:
        username = input("User: ")
        password = pwinput.pwinput(prompt="Pass: ", mask="*")
        code_2fa = pwinput.pwinput(prompt="2FA (optional, press Enter to skip): ", mask="*")
        entered_key = pwinput.pwinput(
            prompt="State Key (Enter to use BOT_STATE_KEY): ", mask="*"
        ).strip()
        state_key = entered_key or env_key
        if not state_key:
            print(f"[Error] State key is required (or set {STATE_KEY_ENV}).", flush=True)
            return
    except KeyboardInterrupt:
        _request_exit()
        return

    if sys.platform == "win32":
        os.environ["QT_OPENGL"] = "angle"
    else:
        os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "offscreen")
        os.environ["PULSE_SERVER"] = ""
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    app = QApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    try:
        with loop:
            loop.run_until_complete(_run_app(app))
    except KeyboardInterrupt:
        _request_exit()


if __name__ == "__main__":
    main()
