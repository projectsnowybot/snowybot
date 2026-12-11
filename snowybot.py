#!/usr/bin/env python3
import asyncio
import json
import math
import os
import signal
import sys
import tempfile
import time
import pwinput

# Enforce software rendering, headless mode, disable GPU/hardware acceleration, and mute audio
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--headless=new "
    "--disable-gpu "
    "--disable-software-rasterizer "
    "--disable-dev-shm-usage "
    "--no-sandbox "
    "--mute-audio "
    "--disable-speech-api"
)

from PyQt5.QtCore import QUrl
from PyQt5.QtWidgets import QApplication, QMainWindow
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEnginePage
import qasync

STATE_FILE = "bot_state.json"
MASTER_STATE_FILE = "bot_master_state.json"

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

last_balance_change_time = float(time.time())
last_observed_balance = 0.0
has_placed_first_bet = False
watchdog_threshold = 5.0
frealie = 0.0

username = ""
password = ""
code_2fa = ""
logged_in = False

_active_window = None


def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    print(f"[Fatal Uncaught Exception] {exc_type.__name__}: {exc_value}", flush=True)
    sys.__excepthook__(exc_type, exc_value, exc_traceback)


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f)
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
        "lowertensbalance_nbalance": round(float(lowertensbalance_nbalance), 8),
        "wobbleFactor": float(wobbleFactor),
        "safetyCheckpoint": round(float(safetyCheckpoint), 8),
        "safetyCheckpointtwo": round(float(safetyCheckpoint), 8),
        "last_seen_timestamp": float(time.time()),
    }
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(bot_state, f)
    except Exception as e:
        print(f"[Error] Failed to save state file: {e}", flush=True)


def load_master_state():
    if os.path.exists(MASTER_STATE_FILE):
        try:
            with open(MASTER_STATE_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"[Error] Failed to load master state file: {e}", flush=True)
    return None


def save_master_state(balance):
    master_state = {"trueOriginalBalance": round(float(balance), 8)}
    try:
        with open(MASTER_STATE_FILE, "w") as f:
            json.dump(master_state, f)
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
    global mybaalance, currentWagerAmount, wobbleFactor, startingPocketChange
    global lowertensbalance_nbalance, safetyCheckpoint, safetyCheckpointtwo, fluffy, fluffytwo

    currentWagerAmount = float(incoming_wager)
    mybaalance = float(await get_balance())

    ten_peanuts_val = round(float(basebet) * 10.0, 8)
    print(
        f"[Calc] in_wager={currentWagerAmount:.8f} basebet={basebet:.8f} bal={mybaalance:.8f} "
        f"lower10={lowertensbalance_nbalance:.8f} safety={safetyCheckpoint:.8f} "
        f"wobble={wobbleFactor} fluffy={fluffy} fluffytwo={fluffytwo}",
        flush=True,
    )
    if (mybaalance>safetyCheckpoint):
        safetyCheckpoint = float(mybaalance)

    if (safetyCheckpointtwo>=(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)):
        safetyCheckpointtwo=float(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
   
    if ((((currentWagerAmount*9)+basebet)>=((mybaalance+basebet)-safetyCheckpointtwo)) and (mybaalance>=safetyCheckpoint) and (mybaalance>=(safetyCheckpointtwo+(ten_peanuts_val*4))) and (mybaalance >= (((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val) + (currentWagerAmount * (fluffytwo+1))))):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = 6.0
        fluffy = 2.9
        fluffytwo = 6.9
        safetyCheckpointtwo = float(((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
        lowertensbalance_nbalance = float((math.ceil(mybaalance / ten_peanuts_val)) * ten_peanuts_val)
        safetyCheckpoint = float(mybaalance+(ten_peanuts_val*4))
   
    if (safetyCheckpointtwo>=(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)):
        safetyCheckpointtwo=float(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
           
    if ((((currentWagerAmount*9)+basebet)>=((mybaalance+basebet)-safetyCheckpointtwo)) and (mybaalance>=safetyCheckpoint) and (mybaalance>=(safetyCheckpointtwo+(ten_peanuts_val*4))) and (mybaalance <= (((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val) + (currentWagerAmount * (fluffytwo))))):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = 6.0
        fluffy = 2.9
        fluffytwo = 6.9
        safetyCheckpointtwo = float(((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
        lowertensbalance_nbalance = float((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)
        safetyCheckpoint = float(mybaalance+(ten_peanuts_val*4))
    
    if (safetyCheckpointtwo>=(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)):
        safetyCheckpointtwo=float(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
           
    if (((currentWagerAmount*2)>=(mybaalance-safetyCheckpointtwo)) and mybaalance >= (((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val) + (currentWagerAmount * (fluffytwo+1)))):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = 4.0
        fluffy = 2.9
        fluffytwo = 6.9
        safetyCheckpointtwo = float(((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
        lowertensbalance_nbalance = float((math.ceil(mybaalance / ten_peanuts_val)) * ten_peanuts_val)
        safetyCheckpoint = float(mybaalance+(ten_peanuts_val*4))
        
    if (((currentWagerAmount*2)>=(mybaalance-safetyCheckpointtwo)) and mybaalance <= (((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val) + (currentWagerAmount * (fluffytwo)))):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = 4.0
        fluffy = 2.9
        fluffytwo = 6.9
        safetyCheckpointtwo = float(((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)
        lowertensbalance_nbalance = float((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)
        safetyCheckpoint = float(mybaalance+(ten_peanuts_val*4))
        
    if (mybaalance > (lowertensbalance_nbalance + (currentWagerAmount * fluffytwo)) and mybaalance < (lowertensbalance_nbalance + (currentWagerAmount * (fluffytwo+1)))):
        print("[Branch] UP -> double", flush=True)
        fluffy = 4.9
        fluffytwo = 4.9
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        lowertensbalance_nbalance = mybaalance
        
    if (mybaalance < (lowertensbalance_nbalance - (currentWagerAmount * fluffy)) and mybaalance > (lowertensbalance_nbalance - (currentWagerAmount * (fluffy+1)))):
        print("[Branch] DOWN -> double", flush=True)
        fluffy = 4.9
        fluffytwo = 4.9
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        lowertensbalance_nbalance = mybaalance

    if (safetyCheckpointtwo>=(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)):
        safetyCheckpointtwo=float(((math.floor(startingPocketChange / ten_peanuts_val)) * ten_peanuts_val)-ten_peanuts_val)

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
        """Poll every `interval` seconds until `self.is_loaded` is True, reloading when `max_wait_before_reload` is reached."""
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
        global watchdog_threshold, has_placed_first_bet, fluffy, fluffytwo, frealie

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
        if master_state and "trueOriginalBalance" in master_state:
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

        calculated_tiny = round(startingPocketChange / 14400, 8)
        basebet = float(savedState.get("basebet", calculated_tiny)) if savedState else calculated_tiny

        currentWagerAmount = (
            float(savedState.get("currentWagerAmount", basebet)) if savedState else basebet
        )
        previousWagerAmount = (
            float(savedState.get("previousWagerAmount", currentWagerAmount)) if savedState else currentWagerAmount
        )
        last_placed_bet = (
            float(savedState.get("last_placed_bet", previousWagerAmount)) if savedState else previousWagerAmount
        )

        ten_peanuts_val = round(basebet * 10.0, 8)
        base_floor = (
            math.floor(mybaalance / ten_peanuts_val) * ten_peanuts_val
            if ten_peanuts_val > 0.0
            else mybaalance
        )
        lowertensbalance_nbalance = (
            float(savedState.get("lowertensbalance_nbalance", base_floor)) if savedState else base_floor
        )
        wobbleFactor = float(savedState.get("wobbleFactor", 6.0)) if savedState else 6.0
        fluffytwo = float(savedState.get("fluffytwo", 6.9)) if savedState else 6.9
        fluffy = float(savedState.get("fluffy", 2.9)) if savedState else 2.9
        safetyCheckpoint = float(savedState.get("safetyCheckpoint", base_floor)) if savedState else base_floor
        safetyCheckpointtwo = float(savedState.get("safetyCheckpoint", float(base_floor-ten_peanuts_val))) if savedState else float(base_floor-ten_peanuts_val)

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

                # If balance is missing or zero or negative: pause watchdog, refresh page, and wait 10s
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
                balance_refreshed = abs(mybaalance - last_observed_balance) > 1e-8

                if balance_refreshed:
                    last_balance_change_time = current_time
                    frealie = mybaalance

                # Watchdog runs ONLY after first bet has been placed and balance is positive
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
                    return

                if balance_refreshed or not has_placed_first_bet:
                    computedNextBet = await calculate_next_progression_step(previousWagerAmount)

                    total_profit = mybaalance - trueOriginalBalance
                    log_bet_info(computedNextBet, mybaalance, total_profit)

                    js_place_bet = f"""
                    (function() {{
                        var bMin = document.getElementById('b_min');
                        var pChance = document.getElementById('pct_chance');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');

                        if (!bMin || !pBet || !aLo) {{ return 'MISSING_CONTROLS'; }}

                        bMin.click();
                        if (pChance) {{
                            pChance.value = '49.5';
                            pChance.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            pChance.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        }}
                        pBet.value = '{computedNextBet:.8f}';
                        pBet.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        pBet.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        aLo.click();
                        return 'PLACED';
                    }})();
                    """
                    place_status = await eval_js(js_place_bet, timeout=2.0)
                    if place_status == "PLACED":
                        first_bet_now = not has_placed_first_bet
                        has_placed_first_bet = True
                        last_observed_balance = mybaalance
                        last_placed_bet = computedNextBet
                        previousWagerAmount = computedNextBet
                        save_state()
                        if first_bet_now:
                            last_balance_change_time = float(time.time())
                        watchdog_threshold = 5.0
                    else:
                        print(f"[Warning] Bet controls not ready ({place_status}); will retry.", flush=True)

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
        last_observed_balance = mybaalance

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
        has_placed_first_bet = False
        watchdog_threshold = 5.0
        last_balance_change_time = float(time.time())
        last_observed_balance = mybaalance

        self._schedule_task(self.refresh_only_sequence())


def _request_exit(signum=None, frame=None):
    global logged_in
    logged_in = False
    print("\n[System] Interrupted by user (Ctrl+C). Exiting...", flush=True)
    app = QApplication.instance()
    if app is not None:
        app.quit()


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
    global username, password, code_2fa
    sys.excepthook = handle_exception
    signal.signal(signal.SIGINT, _request_exit)

    try:
        username = input("User: ")
        password = pwinput.pwinput(prompt="Pass: ", mask="*")
        code_2fa = pwinput.pwinput(prompt="2FA (optional, press Enter to skip): ", mask="*")
    except KeyboardInterrupt:
        _request_exit()
        return

    if sys.platform == "win32":
        os.environ["QT_OPENGL"] = "angle"
    else:
        os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "xcb")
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
