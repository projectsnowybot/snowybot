#!/usr/bin/env python3
import asyncio
import json
import math
import os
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

trueOriginalBalance = float(0.0)
startingPocketChange = float(0.0)
basebet = float(0.0)
backupPeanut = float(0.0)
tenPeanuts = float(0.0)
mybaalance = float(0.0)
previousWalletState = float(0.0)
currentWagerAmount = float(0.0)
previousWagerAmount = float(0.0)
last_placed_bet = float(0.0)
lowertensbalance_nbalance = float(0.0)
wobbleFactor = float(1.0)
fluffy = float(2.9)
fluffytwo = float(6.9)
safetyCheckpoint = float(0.0)
safetyCheckpointtwo = float(0.0)
bob = float(0.0)
beat = 0
last_observed = float(0.0)
forker = float(0.0)
frealie = float(0.0)

last_balance_change_time = float(time.time())
last_observed_balance = float(0.0)
has_placed_first_bet = False
watchdog_threshold = float(15.0)

username = ""
password = ""
code_2fa = ""
logged_in = False

_active_window = None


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


def floor_to_step(value: float, step: float) -> float:
    val_f = float(safe_float(value, 0.0))
    step_f = float(safe_float(step, 0.0))
    if step_f <= 0.0:
        return float(val_f)
    return float(round(float(math.floor(float(val_f / step_f))) * float(step_f), 8))


def ceil_to_step(valuey: float, stepy: float) -> float:
    val_g = float(safe_float(valuey, 0.0))
    step_g = float(safe_float(stepy, 0.0))
    if step_g <= 0.0:
        return float(val_g)
    return float(round(float(math.ceil(float(val_g / step_g))) * float(step_g), 8))


def save_state():
    bot_state = {
        "mybaalance": float(round(float(mybaalance), 8)),
        "startingPocketChange": float(round(float(startingPocketChange), 8)),
        "basebet": float(round(float(basebet), 8)),
        "last_observed": float(round(float(last_observed), 8)),
        "bob": float(round(float(bob), 8)),
        "forker": float(round(float(forker), 8)),
        "backupPeanut": float(round(float(backupPeanut), 8)),
        "tenPeanuts": float(round(float(tenPeanuts), 8)),
        "previousWalletState": float(round(float(previousWalletState), 8)),
        "currentWagerAmount": float(round(float(currentWagerAmount), 8)),
        "previousWagerAmount": float(round(float(previousWagerAmount), 8)),
        "last_placed_bet": float(round(float(last_placed_bet), 8)),
        "fluffytwo": float(fluffytwo),
        "fluffy": float(fluffy),
        "lowertensbalance_nbalance": float(round(float(lowertensbalance_nbalance), 8)),
        "wobbleFactor": float(wobbleFactor),
        "safetyCheckpoint": float(round(float(safetyCheckpoint), 8)),
        "safetyCheckpointtwo": float(round(float(safetyCheckpointtwo), 8)),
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
    master_state = {"trueOriginalBalance": float(round(float(balance), 8))}
    try:
        with open(MASTER_STATE_FILE, "w") as f:
            json.dump(master_state, f)
    except Exception as e:
        print(f"[Error] Failed to save master state file: {e}", flush=True)


async def eval_js(script: str, timeout: float = 2.0):
    global _active_window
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
        return float(round(fallback_bal, 8))
    try:
        data = json.loads(res_json)
        if not isinstance(data, dict) or data.get("error") == "DOM_NOT_READY":
            return float(round(fallback_bal, 8))
        cleaned = str(data.get("balance", fallback_bal)).replace(",", "").strip()
        parsed = safe_float(cleaned, fallback_bal)
        return float(round(float(parsed), 8))
    except Exception as e:
        print(f"[Debug] Get balance parse error: {e} | Raw JSON: {res_json}", flush=True)
        return float(round(fallback_bal, 8))


async def calculate_next_progression_step(incoming_wager: float) -> float:
    global mybaalance, currentWagerAmount, bob, beat, forker, last_observed
    global wobbleFactor, lowertensbalance_nbalance, safetyCheckpoint, basebet
    global backupPeanut, safetyCheckpointtwo, startingPocketChange, fluffy, fluffytwo

    currentWagerAmount = float(incoming_wager)
    latest_bal = float(await get_balance())
    mybaalance = float(latest_bal)
    lowertensbalance_nbalance = float(lowertensbalance_nbalance)
    forker = float(forker)
    safetyCheckpoint = float(safetyCheckpoint)
    safetyCheckpointtwo = float(safetyCheckpointtwo)
    backupPeanut = float(basebet)
    wobbleFactor = float(wobbleFactor)
    fluffy = float(fluffy)
    fluffytwo = float(fluffytwo)
    bob = float(bob)
    last_observed = float(last_observed)

    ten_peanuts_val = float(round(float(basebet) * float(10.0), 8))
    print(
        f"[Calc] in_wager={float(currentWagerAmount):.8f} basebet={float(basebet):.8f} bal={float(mybaalance):.8f} "
        f"lower10={float(lowertensbalance_nbalance):.8f} safety={float(safetyCheckpoint):.8f} "
        f"wobble={float(wobbleFactor)} fluffy={float(fluffy)} fluffytwo={float(fluffytwo)}",
        flush=True,
    )

    if mybaalance > (safetyCheckpoint + (ten_peanuts_val * wobbleFactor)):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = float(basebet)
        wobbleFactor = float(1.0)
        fluffy = float(2.9)
        fluffytwo = float(6.9)
        floored_val = (
            float(round(float(math.floor(float(mybaalance) / float(ten_peanuts_val))) * float(ten_peanuts_val), 8))
            if ten_peanuts_val > 0.0
            else float(mybaalance)
        )
        lowertensbalance_nbalance = float(floored_val)
        safetyCheckpoint = float(floored_val)
    elif mybaalance > (lowertensbalance_nbalance + (currentWagerAmount * fluffytwo)):
        print("[Branch] UP -> double", flush=True)
        fluffy = float(4.9)
        fluffytwo = float(4.9)
        currentWagerAmount = float(round(float(currentWagerAmount) * float(2.0), 8))
        lowertensbalance_nbalance = float(mybaalance)
    elif mybaalance < (lowertensbalance_nbalance - (currentWagerAmount * fluffy)):
        print("[Branch] DOWN -> double", flush=True)
        wobbleFactor = float(0.0)
        fluffy = float(4.9)
        fluffytwo = float(4.9)
        currentWagerAmount = float(round(float(currentWagerAmount) * float(2.0), 8))
        lowertensbalance_nbalance = float(mybaalance)

    currentWagerAmount = float(round(float(currentWagerAmount), 8))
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

        self.watchdog_fail_count = 0
        self.login_fail_count = 0
        self._active_task = None

        self._schedule_task(self.start_full_login_sequence(wipe_data=True))

    def _schedule_task(self, coro):
        if self._active_task is not None and not self._active_task.done():
            self._active_task.cancel()
        self._active_task = asyncio.create_task(coro)
        return self._active_task

    def init_browser_engine(self, wipe_data=False):
        if hasattr(self, "browser") and self.browser is not None:
            try:
                old_page = self.browser.page()
                old_profile = old_page.profile() if old_page else None
                self.browser.setPage(None)
                self.browser.deleteLater()
                if old_page is not None:
                    old_page.deleteLater()
                if old_profile is not None:
                    old_profile.deleteLater()
            except Exception as e:
                print(f"[Debug] Cleanup previous browser warning: {e}", flush=True)

        unique_id = f"{os.getpid()}_{int(time.time() * 1000)}"
        profile_name = f"SnowyProfile_{unique_id}"
        profile_dir = os.path.join(tempfile.gettempdir(), profile_name)
        os.makedirs(profile_dir, exist_ok=True)

        profile = QWebEngineProfile(profile_name, self)
        profile.setPersistentStoragePath(profile_dir)
        profile.setCachePath(profile_dir)

        if wipe_data:
            print("[System] Wiping browser cache, cookies, and site data...", flush=True)
            profile.clearHttpCache()
            profile.clearAllVisitedLinks()
            profile.cookieStore().deleteAllCookies()

        ua_string = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            if sys.platform == "win32"
            else "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        profile.setHttpUserAgent(ua_string)

        page = QWebEnginePage(profile, self)
        self.browser = QWebEngineView()
        self.browser.setPage(page)

        self.is_loaded = False
        page.loadFinished.connect(self._handle_load_finished)

        self.setCentralWidget(self.browser)

    def _handle_load_finished(self, ok):
        if ok:
            print("[Watchdog] Webview successfully finished loading page content.", flush=True)
            self.is_loaded = True
        else:
            self.is_loaded = False

    async def start_full_login_sequence(self, wipe_data=True):
        global logged_in, has_placed_first_bet
        logged_in = False
        has_placed_first_bet = False

        self.init_browser_engine(wipe_data=wipe_data)

        print("[System] Navigating to just-dice.com (headless)...", flush=True)
        self.browser.setUrl(QUrl("https://just-dice.com"))

        print("[System] Waiting 10 seconds for page scripts and WebSocket engine to stabilize...", flush=True)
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
        global username, password, code_2fa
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
                print("[System] Form elements still missing. Reloading webview...", flush=True)
                self.login_fail_count = 0
                self.browser.reload()
                print("[System] Waiting 10 seconds after reload for page stabilization...", flush=True)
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
        global trueOriginalBalance, startingPocketChange, basebet, backupPeanut, tenPeanuts
        global mybaalance, previousWalletState, safetyCheckpoint
        global currentWagerAmount, previousWagerAmount, last_placed_bet, beat
        global lowertensbalance_nbalance, wobbleFactor, safetyCheckpointtwo
        global bob, last_observed, forker, frealie
        global last_observed_balance, last_balance_change_time, logged_in
        global watchdog_threshold, has_placed_first_bet, fluffy, fluffytwo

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
                    f"[System] Balance remained {current_bal:.8f} after {max_balance_retries} checks. "
                    f"Stopping initial balance wait.",
                    flush=True,
                )
                return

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
            trueOriginalBalance = float(current_bal)
            save_master_state(float(trueOriginalBalance))

        savedState = load_state()

        mybaalance = float(current_bal)
        startingPocketChange = (
            float(savedState["startingPocketChange"])
            if (savedState and "startingPocketChange" in savedState and savedState["startingPocketChange"] > 0.0)
            else float(current_bal)
        )

        calculated_tiny = float(round(float(startingPocketChange) / float(144000.0), 8))

        basebet = (
            float(savedState.get("basebet", float(calculated_tiny)))
            if savedState
            else float(calculated_tiny)
        )

        backupPeanut = float(basebet)
        tenPeanuts = (
            float(savedState.get("tenPeanuts", float(round(float(basebet) * float(10.0), 8))))
            if savedState
            else float(round(float(basebet) * float(10.0), 8))
        )

        ten_peanuts_val = float(round(float(basebet) * float(10.0), 8))
        previousWalletState = float(savedState.get("previousWalletState", float(mybaalance))) if savedState else float(mybaalance)

        currentWagerAmount = (
            float(savedState.get("currentWagerAmount", float(basebet))) if savedState else float(backupPeanut)
        )
        previousWagerAmount = (
            float(savedState.get("previousWagerAmount", float(currentWagerAmount))) if savedState else float(currentWagerAmount)
        )
        last_placed_bet = (
            float(savedState.get("last_placed_bet", float(previousWagerAmount))) if savedState else float(previousWagerAmount)
        )

        default_chk = float(mybaalance)
        step_val = float(float(basebet) * float(10.0))
        base_floor = (
            float(round(float(math.floor(float(default_chk) / float(ten_peanuts_val))) * float(ten_peanuts_val), 8))
            if ten_peanuts_val > 0.0 and step_val > 0.0
            else float(default_chk)
        )
        lowertensbalance_nbalance = (
            float(savedState.get("lowertensbalance_nbalance", float(base_floor))) if savedState else float(base_floor)
        )
        wobbleFactor = float(savedState.get("wobbleFactor", float(1.0))) if savedState else float(1.0)
        fluffytwo = float(savedState.get("fluffytwo", float(6.9))) if savedState else float(6.9)
        fluffy = float(savedState.get("fluffy", float(2.9))) if savedState else float(2.9)

        safetyCheckpoint = (
            float(savedState.get("safetyCheckpoint", float(base_floor))) if savedState else float(base_floor)
        )
        safetyCheckpointtwo = (
            float(savedState.get("safetyCheckpointtwo", float(float(base_floor) - float(tenPeanuts))))
            if savedState
            else float(float(base_floor) - float(tenPeanuts))
        )
        bob = float(savedState.get("bob", float(0.0))) if savedState else float(0.0)
        last_observed = float(savedState.get("last_observed", float(mybaalance))) if savedState else float(mybaalance)
        forker = float(savedState.get("forker", float(mybaalance))) if savedState else float(mybaalance)

        last_observed_balance = float(current_bal)
        frealie = float(current_bal)
        current_time = float(time.time())
        last_balance_change_time = float(current_time)
        has_placed_first_bet = False
        watchdog_threshold = float(15.0)
        logged_in = True

        total_profit_init = float(float(mybaalance) - float(trueOriginalBalance))
        print(
            f"[System] Login verified! Balance: {float(mybaalance):.8f} | Master Original: {float(trueOriginalBalance):.8f} "
            f"| Total Profit: {float(total_profit_init):+.8f}",
            flush=True,
        )
        print("[Watchdog] Watchdog will activate after the first bet is placed.", flush=True)
        await asyncio.sleep(10.0)
        await self.run_betting_engine()

    async def run_betting_engine(self):
        global logged_in, mybaalance, last_observed_balance, last_balance_change_time
        global previousWagerAmount, previousWalletState, last_placed_bet
        global trueOriginalBalance, startingPocketChange, currentWagerAmount
        global watchdog_threshold, has_placed_first_bet, frealie

        while logged_in:
            try:
                if not getattr(self, "is_loaded", False):
                    await asyncio.sleep(1.0)
                    continue

                latest_bal = float(await get_balance())
                if latest_bal <= 0.0:
                    if has_placed_first_bet:
                        print(
                            "[Watchdog Warning] Session unauthenticated or balance unavailable after first bet. "
                            "Triggering relogin watchdog...",
                            flush=True,
                        )
                        logged_in = False
                        await self.trigger_watchdog_refresh()
                        return
                    await asyncio.sleep(1.0)
                    continue

                if abs(latest_bal - frealie) > 1e-8:
                    frealie = float(latest_bal)
                    if has_placed_first_bet:
                        last_balance_change_time = float(time.time())

                mybaalance = float(latest_bal)
                current_time = float(time.time())
                delta = float(abs(float(mybaalance) - float(last_observed_balance)))
                reference_bet = float(last_placed_bet) if has_placed_first_bet else float(currentWagerAmount)
                tol = float(max(1e-8, reference_bet * 0.02))
                balance_changed = (delta > 1e-8) and (
                    abs(delta - reference_bet) <= tol
                    or (reference_bet == 0.0 and delta > 0.0)
                )

                if balance_changed:
                    last_balance_change_time = float(current_time)
                    frealie = float(mybaalance)

                if has_placed_first_bet:
                    elapsed_stagnation = float(float(current_time) - float(last_balance_change_time))
                    if elapsed_stagnation >= watchdog_threshold:
                        print("[Watchdog] Balance has stalled, triggering cookie wipe and relogin sequence...", flush=True)
                        await self.trigger_watchdog_refresh()
                        return

                if mybaalance >= (startingPocketChange * 24.0):
                    total_profit = float(float(mybaalance) - float(trueOriginalBalance))
                    print(
                        f"\n[System] TARGET REACHED ({float(mybaalance):.8f}). Total Cumulative Profit: {float(total_profit):+.8f}. "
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

                if balance_changed or not has_placed_first_bet:
                    first_bet_now = not has_placed_first_bet
                    has_placed_first_bet = True
                    self.watchdog_fail_count = 0
                    last_observed_balance = float(mybaalance)
                    computedNextBet = float(await calculate_next_progression_step(float(previousWagerAmount)))

                    total_profit = float(float(mybaalance) - float(trueOriginalBalance))
                    log_bet_info(float(computedNextBet), float(mybaalance), float(total_profit))

                    js_place_bet = f"""
                    (function() {{
                        var bMin = document.getElementById('b_min');
                        var pChance = document.getElementById('pct_chance');
                        var pBet = document.getElementById('pct_bet');
                        var aLo = document.getElementById('a_lo');

                        if (!bMin || !pBet || !aLo) {{ return; }}

                        bMin.click();
                        if (pChance) {{
                            pChance.value = '49.5';
                            pChance.dispatchEvent(new Event('input', {{ bubbles: true }}));
                            pChance.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        }}
                        pBet.value = '{float(computedNextBet):.8f}';
                        pBet.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        pBet.dispatchEvent(new Event('change', {{ bubbles: true }}));
                        aLo.click();
                    }})();
                    """
                    last_placed_bet = float(computedNextBet)
                    previousWagerAmount = float(computedNextBet)
                    previousWalletState = float(mybaalance)
                    await eval_js(js_place_bet, timeout=2.0)
                    if first_bet_now:
                        last_balance_change_time = float(time.time())
                    watchdog_threshold = float(15.0)
                    save_state()

                await asyncio.sleep(1.0)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[Error] Primary betting engine error: {e}", flush=True)
                await asyncio.sleep(1.0)

    async def trigger_watchdog_refresh(self):
        global logged_in, has_placed_first_bet, watchdog_threshold, beat
        global last_balance_change_time, last_observed_balance

        beat = 0
        logged_in = False
        self.is_loaded = False
        self.watchdog_fail_count += 1

        now = float(time.time())
        last_balance_change_time = float(now)
        last_observed_balance = float(0.0)

        print("[Watchdog] Clearing cookies, site data, and restarting full login sequence...", flush=True)

        if hasattr(self, "browser") and self.browser is not None and self.browser.page() is not None:
            self.browser.page().profile().cookieStore().deleteAllCookies()
            self.browser.page().profile().clearHttpCache()

        has_placed_first_bet = False
        watchdog_threshold = float(min(float(watchdog_threshold) + float(5.0), float(30.0)))

        self._schedule_task(self.start_full_login_sequence(wipe_data=True))


async def _run_app(app: QApplication):
    window = SnowyBotWindow()
    quit_future = asyncio.get_running_loop().create_future()
    app.aboutToQuit.connect(lambda: not quit_future.done() and quit_future.set_result(None))
    await quit_future


def main():
    global username, password, code_2fa

    username = input("User: ")
    password = pwinput.pwinput(prompt="Pass: ", mask="*")
    code_2fa = pwinput.pwinput(prompt="2FA (optional, press Enter to skip): ", mask="*")

    if sys.platform == "win32":
        os.environ["QT_OPENGL"] = "angle"
    else:
        os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "xcb")
        os.environ["PULSE_SERVER"] = ""
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    app = QApplication(sys.argv)
    loop = qasync.QEventLoop(app)
    asyncio.set_event_loop(loop)

    with loop:
        loop.run_until_complete(_run_app(app))


if __name__ == "__main__":
    main()
