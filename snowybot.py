#!/usr/bin/env python3
import json
import math
import os
import sys
import time
import pwinput

# Enforce software rendering, disable GPU/hardware acceleration, and mute audio
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--disable-gpu "
    "--disable-software-rasterizer "
    "--disable-dev-shm-usage "
    "--no-sandbox "
    "--mute-audio "
    "--disable-speech-api"
)

from PyQt5.QtCore import QUrl, QTimer, QEventLoop
from PyQt5.QtWidgets import QApplication, QMainWindow
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEnginePage

STATE_FILE = "bot_state.json"
MASTER_STATE_FILE = "bot_master_state.json"

trueOriginalBalance = 0.0
startingPocketChange = 0.0
basebet = 0.0
backupPeanut = 0.0
tenPeanuts = 0.0
mybaalance = 0.0
previousWalletState = 0.0
currentWagerAmount = 0.0
previousWagerAmount = 0.0
last_placed_bet = 0.0
lowertensbalance_nbalance = 0.0
wobbleFactor = 1.0
fluffy = 2.9
fluffytwo = 6.9
safetyCheckpoint = 0.0
safetyCheckpointtwo = 0.0
bob = 0.0
beat = 0
last_observed = 0.0
forker = 0.0
frealie = 0.0

last_balance_change_time = time.time()
last_observed_balance = 0.0
has_placed_first_bet = False
watchdog_threshold = 15.0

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
    val_f = safe_float(value, 0.0)
    step_f = safe_float(step, 0.0)
    if step_f <= 0.0:
        return float(val_f)
    return float(round(float(math.floor(val_f / step_f)) * step_f, 8))


def ceil_to_step(valuey: float, stepy: float) -> float:
    val_g = safe_float(valuey, 0.0)
    step_g = safe_float(stepy, 0.0)
    if step_g <= 0.0:
        return float(val_g)
    return float(round(float(math.ceil(val_g / step_g)) * step_g, 8))


def save_state():
    bot_state = {
        "mybaalance": round(float(mybaalance), 8),
        "startingPocketChange": round(float(startingPocketChange), 8),
        "basebet": round(float(basebet), 8),
        "last_observed": round(float(last_observed), 8),
        "bob": round(float(bob), 8),
        "forker": round(float(forker), 8),
        "backupPeanut": round(float(backupPeanut), 8),
        "tenPeanuts": round(float(tenPeanuts), 8),
        "previousWalletState": round(float(previousWalletState), 8),
        "currentWagerAmount": round(float(currentWagerAmount), 8),
        "previousWagerAmount": round(float(previousWagerAmount), 8),
        "last_placed_bet": round(float(last_placed_bet), 8),
        "fluffytwo": fluffytwo,
        "fluffy": fluffy,
        "lowertensbalance_nbalance": round(float(lowertensbalance_nbalance), 8),
        "wobbleFactor": wobbleFactor,
        "safetyCheckpoint": round(float(safetyCheckpoint), 8),
        "safetyCheckpointtwo": round(float(safetyCheckpointtwo), 8),
        "last_seen_timestamp": time.time(),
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


def get_balance():
    global _active_window
    if (
        not _active_window
        or not hasattr(_active_window, "browser")
        or not getattr(_active_window, "is_loaded", False)
    ):
        return float(mybaalance)

    loop = QEventLoop()
    bal_result = [float(mybaalance)]
    done = [False]

    def finish():
        if not done[0]:
            done[0] = True
            loop.quit()

    def callback(res_json):
        try:
            if res_json:
                data = json.loads(res_json)
                if data.get("error") != "DOM_NOT_READY":
                    bal_result[0] = round(
                        float(str(data.get("balance", mybaalance)).replace(",", "").strip()),
                        8,
                    )
        except Exception as e:
            print(f"[Debug] Get balance parse error: {e} | Raw JSON: {res_json}", flush=True)
        finally:
            finish()

    js_fetch_dom = """
    (function() {
        var bElem = document.getElementById('pct_balance');
        if (!bElem) { return JSON.stringify({error: 'DOM_NOT_READY'}); }
        var bal = bElem.value || '0';
        return JSON.stringify({balance: bal});
    })();
    """
    QTimer.singleShot(2000, finish)
    _active_window.browser.page().runJavaScript(js_fetch_dom, callback)
    loop.exec_()
    return bal_result[0]


def calculate_next_progression_step(incoming_wager):
    global mybaalance, currentWagerAmount, bob, beat, forker, last_observed
    global wobbleFactor, lowertensbalance_nbalance, safetyCheckpoint, basebet
    global backupPeanut, safetyCheckpointtwo, startingPocketChange, fluffy, fluffytwo

    currentWagerAmount = float(incoming_wager)
    mybaalance = float(get_balance())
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

    ten_peanuts_val = round((basebet * 10.0), 8)

    print(
        f"[Calc] in_wager={currentWagerAmount:.8f} basebet={basebet:.8f} bal={mybaalance:.8f} "
        f"lower10={lowertensbalance_nbalance:.8f} safety={safetyCheckpoint:.8f} "
        f"wobble={wobbleFactor} fluffy={fluffy} fluffytwo={fluffytwo}",
        flush=True,
    )

    if mybaalance > (safetyCheckpoint + (ten_peanuts_val * wobbleFactor)):
        print("[Branch] RESET -> basebet", flush=True)
        currentWagerAmount = basebet
        wobbleFactor = 1.0
        fluffy = 2.9
        fluffytwo = 6.9
        floored_bal = (
            float(round(float(math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val, 8))
            if ten_peanuts_val > 0.0
            else float(mybaalance)
        )
        lowertensbalance_nbalance = floored_bal
        safetyCheckpoint = floored_bal
    elif mybaalance > (lowertensbalance_nbalance + (currentWagerAmount * fluffytwo)):
        print("[Branch] UP -> double", flush=True)
        fluffy = 4.9
        fluffytwo = 4.9
        currentWagerAmount = round((currentWagerAmount * 2.0), 8)
        lowertensbalance_nbalance = float(mybaalance)
    elif mybaalance < (lowertensbalance_nbalance - (currentWagerAmount * fluffy)):
        print("[Branch] DOWN -> double", flush=True)
        wobbleFactor = 0.0
        fluffy = 4.9
        fluffytwo = 4.9
        currentWagerAmount = round((currentWagerAmount * 2.0), 8)
        lowertensbalance_nbalance = float(mybaalance)

    currentWagerAmount = round(currentWagerAmount, 8)
    return float(currentWagerAmount)


def log_bet_info(bet_amount, current_balance, total_profit):
    print(
        f"Bet: {bet_amount:.8f} | Balance: {current_balance:.8f} | Total Profit: {total_profit:+.8f}",
        flush=True,
    )


class SnowyBotWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        global _active_window
        _active_window = self

        self.setWindowTitle("Snowy Bot - QtWebEngine")
        self.resize(1024, 768)

        self.watchdog_fail_count = 0
        self.login_fail_count = 0

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.runPrimaryBettingLoop)

        self.poll_timer = QTimer(self)
        self.poll_timer.setSingleShot(True)
        self.poll_timer.timeout.connect(self.poll_balance_step)

        self.start_full_login_sequence(wipe_data=True)

    def init_browser_engine(self, wipe_data=False):
        profile_name = f"SnowyProfile_{time.time()}"
        profile = QWebEngineProfile(profile_name, self)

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
            print("[Watchdog Warning] Webview page load signal received with errors.", flush=True)
            self.is_loaded = False

    def start_full_login_sequence(self, wipe_data=True):
        global logged_in, has_placed_first_bet
        logged_in = False
        has_placed_first_bet = False

        self.init_browser_engine(wipe_data=wipe_data)

        print("[System] Navigating to just-dice.com...", flush=True)
        self.browser.setUrl(QUrl("https://just-dice.com"))

        print("[System] Waiting 30 seconds for page scripts and WebSocket engine to stabilize...", flush=True)
        QTimer.singleShot(30000, self.open_account_tab)

    def open_account_tab(self):
        print("[System] Dismissing modals and locating Account/Login interface...", flush=True)
        js_nav = """
        (function() {
            var closeBtn = document.querySelector('a.fancybox-item.fancybox-close');
            if (closeBtn) { closeBtn.click(); }

            if (document.getElementById('myuser')) { return 'ALREADY_VISIBLE'; }

            var elements = Array.from(document.querySelectorAll('a, button, span, div'));
            var target = elements.find(el => {
                var txt = el.textContent.trim().toLowerCase();
                return txt === 'account' || txt === 'login' || txt.includes('account') || txt.includes('login');
            });

            if (target) {
                target.click();
                return 'CLICKED';
            }
            return 'NOT_FOUND';
        })();
        """
        self.browser.page().runJavaScript(js_nav, self._after_account_click)

    def _after_account_click(self, status):
        print(f"[System] Account tab navigation result: {status}", flush=True)
        print("[System] Waiting 30 seconds for account tab and login input fields...", flush=True)
        QTimer.singleShot(30000, self.submit_login_credentials)

    def submit_login_credentials(self):
        global username, password, code_2fa
        print("[System] Submitting authentication payload to DOM...", flush=True)

        u_js = json.dumps(username)
        p_js = json.dumps(password)
        tfa_js = json.dumps(code_2fa.strip() if code_2fa else "")

        js_login = f"""
        (function() {{
            var closeBtn = document.querySelector('a.fancybox-item.fancybox-close');
            if (closeBtn) {{ closeBtn.click(); }}

            var uEl = document.getElementById('myuser');
            var pEl = document.getElementById('mypass');
            var cEl = document.getElementById('mycode');
            var okEl = document.getElementById('myok');

            if (!uEl || !pEl || !okEl) {{
                var elements = Array.from(document.querySelectorAll('a, button, span, div'));
                var target = elements.find(el => {{
                    var txt = el.textContent.trim().toLowerCase();
                    return txt === 'account' || txt === 'login' || txt.includes('account') || txt.includes('login');
                }});
                if (target) {{ target.click(); }}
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
        self.browser.page().runJavaScript(js_login, self._after_login_submitted)

    def _after_login_submitted(self, status):
        print(f"[System] Credentials action: {status}", flush=True)
        if status == "MISSING_FIELDS":
            self.login_fail_count += 1
            if self.login_fail_count >= 2:
                print("[System] Form elements still missing. Reloading webview...", flush=True)
                self.login_fail_count = 0
                self.browser.reload()
                print("[System] Waiting 30 seconds after reload for page stabilization...", flush=True)
                QTimer.singleShot(30000, self.open_account_tab)
            else:
                print(
                    f"[System] Form elements not ready yet (Attempt {self.login_fail_count}/2). "
                    f"Retrying submission in 5 seconds...",
                    flush=True,
                )
                QTimer.singleShot(5000, self.submit_login_credentials)
        else:
            self.login_fail_count = 0
            print("[System] Waiting 30 seconds for post-login stabilization...", flush=True)
            QTimer.singleShot(30000, self.init_bot_state)

    def init_bot_state(self):
        global trueOriginalBalance, startingPocketChange, basebet, backupPeanut, tenPeanuts
        global mybaalance, previousWalletState, safetyCheckpoint
        global currentWagerAmount, previousWagerAmount, last_placed_bet, beat
        global lowertensbalance_nbalance, wobbleFactor, safetyCheckpointtwo
        global bob, last_observed, forker, frealie
        global last_observed_balance, last_balance_change_time, logged_in
        global watchdog_threshold, has_placed_first_bet, fluffy, fluffytwo

        current_bal = get_balance()

        if current_bal <= 0 and not logged_in:
            print(f"[System] Balance read {current_bal} or session pending... re-checking balance in 5s", flush=True)
            QTimer.singleShot(5000, self.init_bot_state)
            return

        master_state = load_master_state()
        if master_state and "trueOriginalBalance" in master_state:
            trueOriginalBalance = float(master_state["trueOriginalBalance"])
        else:
            trueOriginalBalance = current_bal
            save_master_state(trueOriginalBalance)

        savedState = load_state()

        mybaalance = float(current_bal)
        startingPocketChange = (
            float(savedState["startingPocketChange"])
            if (savedState and "startingPocketChange" in savedState and float(savedState["startingPocketChange"]) > 0)
            else float(current_bal)
        )

        calculated_tiny = float(round((startingPocketChange / 144000), 8))

        basebet = (
            float(savedState.get("basebet", float(calculated_tiny)))
            if savedState
            else float(calculated_tiny)
        )

        backupPeanut = basebet
        tenPeanuts = (
            float(savedState.get("tenPeanuts", (round((basebet * 10.0), 8))))
            if savedState
            else (round((basebet * 10.0), 8))
        )

        previousWalletState = float(savedState.get("previousWalletState", mybaalance)) if savedState else mybaalance

        currentWagerAmount = (
            float(savedState.get("currentWagerAmount", basebet)) if savedState else backupPeanut
        )
        previousWagerAmount = (
            float(savedState.get("previousWagerAmount", currentWagerAmount)) if savedState else currentWagerAmount
        )
        last_placed_bet = (
            float(savedState.get("last_placed_bet", previousWagerAmount)) if savedState else previousWagerAmount
        )

        default_chk = float(mybaalance)
        step_val = float(basebet * 10.0)
        base_floor = (
            float(round(float(math.floor(default_chk / step_val)) * step_val, 8))
            if step_val > 0.0
            else float(default_chk)
        )
        lowertensbalance_nbalance = (
            float(savedState.get("lowertensbalance_nbalance", base_floor)) if savedState else base_floor
        )
        wobbleFactor = float(savedState.get("wobbleFactor", 1.0)) if savedState else 1.0
        fluffytwo = float(savedState.get("fluffytwo", 6.9)) if savedState else 6.9
        fluffy = float(savedState.get("fluffy", 2.9)) if savedState else 2.9

        safetyCheckpoint = float(savedState.get("safetyCheckpoint", base_floor)) if savedState else base_floor
        safetyCheckpointtwo = (
            float(savedState.get("safetyCheckpointtwo", (base_floor - tenPeanuts)))
            if savedState
            else (base_floor - tenPeanuts)
        )
        bob = float(savedState.get("bob", 0.0)) if savedState else 0.0
        last_observed = float(savedState.get("last_observed", float(mybaalance))) if savedState else float(mybaalance)
        forker = float(savedState.get("forker", float(mybaalance))) if savedState else float(mybaalance)

        last_observed_balance = current_bal
        frealie = float(current_bal)
        current_time = time.time()
        last_balance_change_time = current_time
        has_placed_first_bet = False
        watchdog_threshold = 15.0
        logged_in = True

        total_profit_init = mybaalance - trueOriginalBalance
        print(
            f"[System] Login verified! Balance: {mybaalance:.8f} | Master Original: {trueOriginalBalance:.8f} "
            f"| Total Profit: {total_profit_init:+.8f}",
            flush=True,
        )
        print("[Watchdog] Dynamic 15-second activity & betting stall watchdog is active and monitoring.", flush=True)
        self.timer.start(10000)

    def runPrimaryBettingLoop(self):
        global logged_in, mybaalance, last_observed_balance, last_balance_change_time
        global previousWagerAmount, previousWalletState, last_placed_bet
        global trueOriginalBalance, startingPocketChange, currentWagerAmount
        global watchdog_threshold, has_placed_first_bet, frealie

        try:
            if not logged_in or not getattr(self, "is_loaded", False):
                return

            mybaalance = get_balance()
            if mybaalance <= 0:
                print(
                    "[Watchdog Warning] Session unauthenticated or balance unavailable. Triggering relogin watchdog...",
                    flush=True,
                )
                logged_in = False
                self.trigger_watchdog_refresh()
                return

            current_time = time.time()
            delta = abs(float(mybaalance) - float(last_observed_balance))
            reference_bet = float(last_placed_bet) if has_placed_first_bet else float(currentWagerAmount)
            tol = max(1e-8, reference_bet * 0.02)
            balance_changed = (delta > 1e-8) and (
                abs(delta - reference_bet) <= tol or (reference_bet == 0.0 and delta > 0.0)
            )

            if balance_changed:
                last_balance_change_time = current_time
                frealie = float(mybaalance)

            elapsed_stagnation = current_time - last_balance_change_time
            if elapsed_stagnation >= watchdog_threshold:
                print("[Watchdog] Balance has stalled, triggering cookie wipe and relogin sequence...", flush=True)
                self.trigger_watchdog_refresh()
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
                sys.exit(0)

            if balance_changed or not has_placed_first_bet:
                has_placed_first_bet = True
                self.watchdog_fail_count = 0
                last_observed_balance = float(mybaalance)
                computedNextBet = calculate_next_progression_step(previousWagerAmount)

                total_profit = mybaalance - trueOriginalBalance
                log_bet_info(computedNextBet, mybaalance, total_profit)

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
                    pBet.value = '{computedNextBet:.8f}';
                    pBet.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    pBet.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    aLo.click();
                }})();
                """
                last_placed_bet = float(computedNextBet)
                previousWagerAmount = float(computedNextBet)
                previousWalletState = float(mybaalance)
                self.browser.page().runJavaScript(js_place_bet)
                watchdog_threshold = 15.0
                save_state()

            self.poll_timer.start(1000)
        except SystemExit:
            raise
        except Exception as e:
            print(f"[Error] Primary betting loop error: {e}", flush=True)
            if logged_in:
                self.poll_timer.start(1000)

    def poll_balance_step(self):
        global frealie, last_balance_change_time
        try:
            if not logged_in or not getattr(self, "is_loaded", False):
                return

            latest_bal = get_balance()
            if abs(latest_bal - frealie) > 1e-8:
                frealie = float(latest_bal)
                last_balance_change_time = time.time()
                self.timer.start(0)
                return

            if (time.time() - last_balance_change_time) >= watchdog_threshold:
                self.timer.start(0)
                return

            self.poll_timer.start(1000)
        except Exception as e:
            print(f"[Error] Balance poll error: {e}", flush=True)
            if logged_in:
                self.poll_timer.start(1000)

    def trigger_watchdog_refresh(self):
        global logged_in, has_placed_first_bet, watchdog_threshold, beat
        global last_balance_change_time, last_observed_balance

        beat = 0
        self.timer.stop()
        self.poll_timer.stop()
        logged_in = False
        self.is_loaded = False
        self.watchdog_fail_count += 1

        now = time.time()
        last_balance_change_time = now
        last_observed_balance = 0.0

        print("[Watchdog] Clearing cookies, site data, and restarting full login sequence...", flush=True)

        self.browser.page().profile().cookieStore().deleteAllCookies()
        self.browser.page().profile().clearHttpCache()

        has_placed_first_bet = False
        watchdog_threshold = min(watchdog_threshold + 5.0, 30.0)

        self.start_full_login_sequence(wipe_data=True)


def main():
    global username, password, code_2fa

    username = input("User: ")
    password = pwinput.pwinput(prompt="Pass: ", mask="*")
    code_2fa = pwinput.pwinput(prompt="2FA (optional, press Enter to skip): ", mask="*")

    if sys.platform == "win32":
        os.environ["QT_OPENGL"] = "angle"
    else:
        os.environ["QT_QPA_PLATFORM"] = "xcb"
        os.environ["PULSE_SERVER"] = ""
        os.environ["SDL_AUDIODRIVER"] = "dummy"

    app = QApplication(sys.argv)
    window = SnowyBotWindow()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()