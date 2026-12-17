#!/usr/bin/env python3
import asyncio
import json
import math
import os
import random
import string
import sys
import threading
import time
import aiohttp
import pwinput

STATE_FILE = "bot_state_wolfbet.json"
MASTER_STATE_FILE = "bot_master_state_wolfbet.json"
API_BASE_URL = "https://wolfbet.com/api/v1"

# Financial variables initialized safely as floats
trueOriginalBalance = float(0.0)
startingPocketChange = float(0.0)
tinyPeanutSize = float(0.0)
backupPeanut = float(0.0)
tenPeanuts = float(0.0)
walletStash = float(0.0)
bob = float(0.0)
previousWalletState = float(0.0)
currentWagerAmount = float(0.0)
previousWagerAmount = float(0.0)
checkpointJuice = float(0.0)
wobbleFactor = float(1.0)
safetyCheckpoint = float(0.0)
safetyCheckpointtwo = float(0.0)
last_observed = float(0.0)
beat = 0
forker = float(0.0)
targetBalance = float(144.0)

last_observed_balance = float(0.0)
last_balance_change_time = float(time.time())
last_bet_time = float(time.time())
watchdog_threshold = float(10.0)

api_token = ""
currency_symbol = "usdt"
active_client_seed = ""
auto_rotate_interval = 0
total_bets_placed = 0
had_api_error_since_last_step = False
reconnect_requested = False
session_lock = asyncio.Lock()
bet_lock = asyncio.Lock()
active_session: aiohttp.ClientSession | None = None
active_connector: aiohttp.TCPConnector | None = None


class ProgressionMismatchExit(Exception):
    pass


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
    if step_f <= float(0.0):
        return float(val_f)
    return float(round(float(math.floor(val_f / step_f)) * step_f, 8))


def load_state():
    global walletStash, currentWagerAmount, bob, previousWagerAmount, last_observed, forker
    global checkpointJuice, wobbleFactor, safetyCheckpoint, safetyCheckpointtwo
    global tinyPeanutSize, backupPeanut, tenPeanuts, startingPocketChange, previousWalletState

    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
                walletStash = safe_float(data.get("walletStash", walletStash), walletStash)
                forker = safe_float(data.get("forker", forker), forker)
                bob = safe_float(data.get("bob", bob), bob)
                startingPocketChange = safe_float(data.get("startingPocketChange", startingPocketChange), startingPocketChange)
                tinyPeanutSize = safe_float(data.get("tinyPeanutSize", tinyPeanutSize), tinyPeanutSize)
                backupPeanut = safe_float(data.get("backupPeanut", backupPeanut), backupPeanut)
                tenPeanuts = safe_float(data.get("tenPeanuts", tenPeanuts), tenPeanuts)
                previousWalletState = safe_float(data.get("previousWalletState", previousWalletState), previousWalletState)
                currentWagerAmount = safe_float(data.get("currentWagerAmount", currentWagerAmount), currentWagerAmount)
                previousWagerAmount = safe_float(data.get("previousWagerAmount", previousWagerAmount), previousWagerAmount)
                checkpointJuice = safe_float(data.get("checkpointJuice", checkpointJuice), checkpointJuice)
                wobbleFactor = safe_float(data.get("wobbleFactor", wobbleFactor), wobbleFactor)
                safetyCheckpoint = safe_float(data.get("safetyCheckpoint", safetyCheckpoint), safetyCheckpoint)
                safetyCheckpointtwo = safe_float(data.get("safetyCheckpointtwo", safetyCheckpointtwo), safetyCheckpointtwo)
                last_observed = safe_float(data.get("last_observed", last_observed), last_observed)
        except Exception:
            pass


def save_state():
    bot_state = {
        "walletStash": float(round(safe_float(walletStash), 8)),
        "startingPocketChange": float(round(safe_float(startingPocketChange), 8)),
        "last_observed": float(round(safe_float(last_observed), 8)),
        "forker": float(round(safe_float(forker), 8)),
        "bob": float(round(safe_float(bob), 8)),
        "tinyPeanutSize": float(round(safe_float(tinyPeanutSize), 8)),
        "backupPeanut": float(round(safe_float(backupPeanut), 8)),
        "tenPeanuts": float(round(safe_float(tenPeanuts), 8)),
        "previousWalletState": float(round(safe_float(previousWalletState), 8)),
        "currentWagerAmount": float(round(safe_float(currentWagerAmount), 8)),
        "previousWagerAmount": float(round(safe_float(previousWagerAmount), 8)),
        "checkpointJuice": float(round(safe_float(checkpointJuice), 8)),
        "wobbleFactor": safe_float(wobbleFactor, 1.0),
        "safetyCheckpoint": float(round(safe_float(safetyCheckpoint), 8)),
        "safetyCheckpointtwo": float(round(safe_float(safetyCheckpointtwo), 8)),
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
    master_state = {"trueOriginalBalance": float(round(safe_float(balance), 8))}
    try:
        with open(MASTER_STATE_FILE, "w") as f:
            json.dump(master_state, f)
    except Exception as e:
        print(f"[Error] Failed to save master state file: {e}", flush=True)


def generate_random_seed(length=16):
    chars = string.ascii_letters + string.digits
    return "".join(random.choices(chars, k=length))


async def create_http_client():
    connector = aiohttp.TCPConnector(limit=1, limit_per_host=1, force_close=True)
    session = aiohttp.ClientSession(connector=connector)
    return session, connector


async def close_http_client(session, connector):
    if session is not None and not session.closed:
        try:
            await session.close()
        except Exception:
            pass
    if connector is not None and not connector.closed:
        try:
            await connector.close()
        except Exception:
            pass


async def get_live_session():
    async with session_lock:
        if active_session is not None and not active_session.closed:
            return active_session
    return None


async def api_request_async(endpoint, method="GET", payload=None, max_retries=3, retry_on_400=True):
    global had_api_error_since_last_step
    headers = {
        "Authorization": f"Bearer {api_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    url = f"{API_BASE_URL}/{endpoint}"
    backoff_factor = float(0.5)

    for attempt in range(max_retries):
        sess = await get_live_session()
        if sess is None:
            had_api_error_since_last_step = True
            await asyncio.sleep(float(0.2))
            continue

        try:
            if method == "GET":
                async with sess.get(url, headers=headers, timeout=10) as response:
                    text = await response.text()
                    if response.status == 200:
                        return json.loads(text) if text else {}
                    had_api_error_since_last_step = True
                    if response.status == 429:
                        print(f"\n[API Error 429] ({endpoint}) Server response: {text}", flush=True)
                        await asyncio.sleep(float(1.0 * (2.0 ** float(attempt))))
                        continue
                    if response.status == 400 and not retry_on_400:
                        print(f"\n[API Error 400] ({endpoint}) Server response: {text}", flush=True)
                        return None
                    await asyncio.sleep(float(backoff_factor * (2.0 ** float(attempt))))
            elif method == "POST":
                async with sess.post(url, headers=headers, json=payload, timeout=10) as response:
                    text = await response.text()
                    if response.status == 200:
                        return json.loads(text) if text else {}
                    had_api_error_since_last_step = True
                    print(f"\n[API Error {response.status}] ({endpoint}) Server response: {text}", flush=True)
                    if response.status == 400 and not retry_on_400:
                        return None
                    if response.status == 429:
                        await asyncio.sleep(float(1.0 * (2.0 ** float(attempt))))
                        continue
                    await asyncio.sleep(float(backoff_factor * (2.0 ** float(attempt))))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            had_api_error_since_last_step = True
            print(f"\n[API Exception] ({endpoint} [{type(e).__name__}]): {e}", flush=True)
            await asyncio.sleep(float(backoff_factor * (2.0 ** float(attempt))))

    return None


async def set_client_seed_async(seed_string):
    if not seed_string:
        return False
    payload = {"client_seed": seed_string}
    response = await api_request_async(
        "user/seed/refresh",
        method="POST",
        payload=payload,
        max_retries=1,
        retry_on_400=False,
    )
    if response is not None:
        print(f"\n[Provably Fair] Client seed successfully updated to: {seed_string}", flush=True)
        return True
    print("\n[Warning] Skipped/failed client seed refresh.", flush=True)
    return False


async def _handle_enter_seed_rotation():
    global active_client_seed
    new_seed = generate_random_seed()
    success = await set_client_seed_async(new_seed)
    if success:
        active_client_seed = new_seed


async def console_seed_input_listener(stop_event: asyncio.Event):
    loop = asyncio.get_running_loop()
    print("\n[Console] Press [Enter] anytime to manually generate and rotate a random client seed.", flush=True)

    fd = None
    try:
        if sys.stdin is not None and not sys.stdin.closed and hasattr(sys.stdin, "fileno"):
            fd = sys.stdin.fileno()
    except Exception:
        fd = None

    if fd is not None and os.name != "nt":
        reader_added = False
        queue: asyncio.Queue = asyncio.Queue()

        def _on_stdin_readable():
            try:
                line = os.read(fd, 1024)
                if line:
                    queue.put_nowait(line)
            except OSError:
                pass

        try:
            loop.add_reader(fd, _on_stdin_readable)
            reader_added = True
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(queue.get(), timeout=0.5)
                    await _handle_enter_seed_rotation()
                except asyncio.TimeoutError:
                    continue
        except (ValueError, OSError, NotImplementedError):
            reader_added = False
        finally:
            if reader_added:
                try:
                    loop.remove_reader(fd)
                except Exception:
                    pass
        if reader_added:
            return

    def _daemon_reader():
        while not stop_event.is_set():
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                if not stop_event.is_set() and not loop.is_closed():
                    loop.call_soon_threadsafe(asyncio.create_task, _handle_enter_seed_rotation())
            except Exception:
                break

    t = threading.Thread(target=_daemon_reader, name="stdin-seed-listener", daemon=True)
    t.start()
    while not stop_event.is_set():
        await asyncio.sleep(0.5)


async def get_user_balance_async():
    data = await api_request_async("user/balances", method="GET", max_retries=2)
    if not data:
        return None

    target = currency_symbol.lower()
    balances_list = []

    if isinstance(data, dict):
        if "balances" in data and isinstance(data["balances"], list):
            balances_list = data["balances"]
        else:
            for _, v in data.items():
                if isinstance(v, list):
                    balances_list = v
                    break
    elif isinstance(data, list):
        balances_list = data

    for item in balances_list:
        if isinstance(item, dict):
            curr_name = str(item.get("currency", "")).lower()
            if curr_name == target:
                try:
                    return float(item.get("amount", float(0.0)))
                except (ValueError, TypeError):
                    pass

    return None


def extract_balance_from_bet_response(bet_response):
    if not isinstance(bet_response, dict) or "bet" not in bet_response:
        return None

    user_bal_obj = bet_response.get("user_balance")
    if isinstance(user_bal_obj, dict):
        for k in ["amount", "balance", "value"]:
            if k in user_bal_obj:
                try:
                    return float(user_bal_obj[k])
                except (ValueError, TypeError):
                    pass
    elif isinstance(user_bal_obj, (int, float, str)):
        try:
            return float(user_bal_obj)
        except (ValueError, TypeError):
            pass
    elif "balance" in bet_response:
        try:
            return float(bet_response["balance"])
        except (ValueError, TypeError):
            pass

    return None


async def calculate_next_progression_step(incoming_wager):
    global walletStash, currentWagerAmount, bob, wobbleFactor, forker
    global checkpointJuice, safetyCheckpoint, tinyPeanutSize, backupPeanut
    global safetyCheckpointtwo, last_observed, beat, had_api_error_since_last_step

    currentWagerAmount = float(incoming_wager)
    mybaalance = float(walletStash)
    checkpointJuice = float(checkpointJuice)
    forker = float(forker)
    safetyCheckpoint = float(safetyCheckpoint)
    safetyCheckpointtwo = float(safetyCheckpointtwo)
    basebet = float(tinyPeanutSize)
    wobbleFactor = float(wobbleFactor)
    bob = float(bob)
    walletStash = float(walletStash)
    last_observed = float(last_observed)

    if beat > 0:
        if had_api_error_since_last_step:
            print("[Recovery] Resyncing last_observed balance after API error/reconnect.", flush=True)
            last_observed = float(mybaalance)
            had_api_error_since_last_step = False
        else:
            soulp = mybaalance - last_observed
            souly = last_observed - mybaalance
            wageredcorrect = (
                (((soulp - incoming_wager) <= 0.00000001) and ((soulp - incoming_wager) > (0 - 0.00000001)))
                or (((souly - incoming_wager) <= 0.00000001) and ((souly - incoming_wager) > (0 - 0.00000001)))
            )
            if not wageredcorrect:
                raise ProgressionMismatchExit("Balance delta did not match expected wager.")
            last_observed = float(mybaalance)

    if beat <= 0:
        last_observed = float(mybaalance)
        had_api_error_since_last_step = False

    ten_peanuts_val = round(float(basebet) * 10.0, 8)
    sevens = round(float(basebet) * 6.9, 8)
    eights = round(float(basebet) * 7.9, 8)
    lowerteen = ((math.floor(mybaalance / ten_peanuts_val)) * ten_peanuts_val)

    if mybaalance >= (safetyCheckpointtwo + (ten_peanuts_val * wobbleFactor)):
        print("RESET basebet")
        currentWagerAmount = float(basebet)
        wobbleFactor = 1.0
        safetyCheckpoint = float(lowerteen)
        safetyCheckpointtwo = float(lowerteen)
    if (mybaalance > (lowerteen + sevens)) and (mybaalance < (lowerteen + eights)) and (mybaalance < safetyCheckpoint):
        print("DOWN double")
        wobbleFactor = 0.0
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        safetyCheckpoint = float(mybaalance)
    if (mybaalance > (lowerteen + sevens)) and (mybaalance < (lowerteen + eights)) and (mybaalance > safetyCheckpoint):
        print("UP double")
        currentWagerAmount = round(currentWagerAmount * 2.0, 8)
        safetyCheckpoint = float(mybaalance)

    beat += 1
    currentWagerAmount = round(currentWagerAmount, 8)
    return float(currentWagerAmount)


def log_bet_info(bet_amount, current_balance, total_profit):
    print(f"Bet: {float(bet_amount):.8f} | Balance: {float(current_balance):.8f} | Total Profit: {float(total_profit):+.8f}", flush=True)


async def place_next_bet_cycle():
    global walletStash, last_observed_balance, previousWagerAmount, trueOriginalBalance
    global last_balance_change_time, last_bet_time, total_bets_placed

    async with bet_lock:
        if auto_rotate_interval > 0 and total_bets_placed > 0 and total_bets_placed % auto_rotate_interval == 0:
            rand_seed = generate_random_seed()
            print(f"\n[Auto-Rotate] Reached {total_bets_placed} bets. Generating new random seed...", flush=True)
            await set_client_seed_async(rand_seed)

        computedNextBet = float(await calculate_next_progression_step(float(previousWagerAmount)))
        total_profit = float(walletStash - trueOriginalBalance)
        log_bet_info(float(computedNextBet), float(walletStash), float(total_profit))

        bet_payload = {
            "currency": currency_symbol.lower(),
            "game": "dice",
            "amount": f"{float(computedNextBet):.8f}",
            "rule": "under",
            "multiplier": "2",
            "bet_value": "49.5",
        }

        previousWagerAmount = float(computedNextBet)
        last_bet_time = float(time.time())
        bet_response = await api_request_async("bet/place", method="POST", payload=bet_payload, max_retries=2)
        total_bets_placed += 1

        parsed_bal = extract_balance_from_bet_response(bet_response)
        if parsed_bal is not None:
            parsed_f = float(parsed_bal)
            if not math.isclose(parsed_f, float(walletStash), abs_tol=float(1e-9)):
                last_balance_change_time = float(time.time())
            walletStash = parsed_f
            last_observed_balance = parsed_f
            save_state()


async def initialize_bot_state_async():
    global trueOriginalBalance, startingPocketChange, tinyPeanutSize, backupPeanut, tenPeanuts
    global walletStash, previousWalletState, currentWagerAmount, previousWagerAmount
    global checkpointJuice, wobbleFactor, safetyCheckpoint, safetyCheckpointtwo
    global forker, last_observed, bob, last_observed_balance, last_balance_change_time, last_bet_time

    current_bal = await get_user_balance_async()
    if current_bal is None:
        print(f"[System] Failed to fetch initial balance for '{currency_symbol.upper()}' from WolfBet API.", flush=True)
        return False

    current_bal_f = float(current_bal)

    if active_client_seed:
        await set_client_seed_async(active_client_seed)

    master_state = load_master_state()
    if master_state and "trueOriginalBalance" in master_state:
        trueOriginalBalance = float(master_state["trueOriginalBalance"])
    else:
        trueOriginalBalance = float(current_bal_f)
        save_master_state(trueOriginalBalance)

    savedState = load_state()

    startingPocketChange = float(current_bal_f)
    walletStash = float(current_bal_f)

    calculated_tiny = float(startingPocketChange / float(144000.0))
    tinyPeanutSize = float(savedState.get("tinyPeanutSize", float(calculated_tiny))) if savedState else float(calculated_tiny)
    backupPeanut = float(savedState.get("backupPeanut", tinyPeanutSize)) if savedState else float(tinyPeanutSize)
    tenPeanuts = float(savedState.get("tenPeanuts", float(tinyPeanutSize * float(10.0)))) if savedState else float(tinyPeanutSize * float(10.0))

    previousWalletState = float(savedState.get("previousWalletState", walletStash)) if savedState else float(walletStash)
    currentWagerAmount = float(savedState.get("currentWagerAmount", tinyPeanutSize)) if savedState else float(tinyPeanutSize)
    previousWagerAmount = float(savedState.get("previousWagerAmount", float(currentWagerAmount))) if savedState else float(currentWagerAmount)

    default_chk = float(walletStash)
    chk_calc = float(floor_to_step(default_chk, float(tinyPeanutSize * 10.0)))
    checkpointJuice = float(savedState.get("checkpointJuice", chk_calc)) if savedState else float(chk_calc)
    wobbleFactor = float(savedState.get("wobbleFactor", float(1.0))) if savedState else float(1.0)
    safetyCheckpoint = float(savedState.get("safetyCheckpoint", chk_calc)) if savedState else float(chk_calc)
    safetyCheckpointtwo = float(savedState.get("safetyCheckpointtwo", float(chk_calc))) if savedState else float(chk_calc)

    now = float(time.time())
    last_observed_balance = float(current_bal_f)
    forker = float(savedState.get("forker", current_bal_f)) if savedState else float(current_bal_f)
    last_observed = float(savedState.get("last_observed", current_bal_f)) if savedState else float(current_bal_f)
    bob = float(savedState.get("bob", float(0.0))) if savedState else float(0.0)
    last_balance_change_time = now
    last_bet_time = now

    total_profit_init = float(walletStash - trueOriginalBalance)
    print(f"[System] Connected to WolfBet! Balance: {walletStash:.8f} {currency_symbol.upper()} | Master Original: {trueOriginalBalance:.8f} | Total Profit: {total_profit_init:+.8f}", flush=True)
    return True


async def reconnect_api(reason="", rerun_bet=False):
    global active_session, active_connector
    global walletStash, last_observed_balance, last_observed, had_api_error_since_last_step
    global last_balance_change_time, last_bet_time, reconnect_requested

    async with session_lock:
        print(f"\n[Watchdog] Reconnecting API & refreshing state ({reason})...", flush=True)
        old_session, old_connector = active_session, active_connector
        new_session, new_connector = await create_http_client()
        active_session, active_connector = new_session, new_connector
        await close_http_client(old_session, old_connector)

        now = float(time.time())
        last_bet_time = now
        last_balance_change_time = now
        had_api_error_since_last_step = True

        load_state()
        bal_check = await get_user_balance_async()
        if bal_check is not None:
            bal_f = float(bal_check)
            walletStash = bal_f
            last_observed_balance = bal_f
            last_observed = bal_f
            print(f"[Watchdog] Refreshed balance: {walletStash:.8f} {currency_symbol.upper()}", flush=True)

        save_state()
        reconnect_requested = False

    if rerun_bet:
        print("[Watchdog] Rerunning bet after refresh & API reconnect...", flush=True)
        await place_next_bet_cycle()


async def watchdog_loop(stop_event: asyncio.Event):
    global last_balance_change_time, last_bet_time, reconnect_requested

    while not stop_event.is_set():
        try:
            await asyncio.sleep(float(1.0))
        except asyncio.CancelledError:
            break
        if stop_event.is_set():
            break

        if bet_lock.locked() or session_lock.locked():
            continue

        now = float(time.time())
        no_bet_elapsed = now - float(last_bet_time)
        no_balance_change_elapsed = now - float(last_balance_change_time)

        if no_bet_elapsed > float(watchdog_threshold) and no_balance_change_elapsed > float(watchdog_threshold):
            reconnect_requested = True
            await reconnect_api(
                f"no bet for {no_bet_elapsed:.1f}s and balance unchanged for {no_balance_change_elapsed:.1f}s",
                rerun_bet=True,
            )


async def _cancel_background_tasks(tasks, stop_event: asyncio.Event):
    stop_event.set()
    for t in tasks:
        if t is not None and not t.done():
            t.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


async def run_betting_loop():
    global walletStash, last_observed_balance, trueOriginalBalance
    global last_balance_change_time, last_bet_time, reconnect_requested
    global active_session, active_connector

    stop_event = asyncio.Event()
    background_tasks = []

    active_session, active_connector = await create_http_client()
    try:
        ok = await initialize_bot_state_async()
        if not ok:
            return

        seed_task = asyncio.create_task(console_seed_input_listener(stop_event))
        background_tasks.append(seed_task)

        print("[System] Entering safe 100ms polling balance check loop (10s watchdog starts after first bet)...", flush=True)

        # Immediately place the first bet after API login & initial state refresh
        await place_next_bet_cycle()

        # Start the 10s watchdog only AFTER the first bet completes
        now = float(time.time())
        last_bet_time = now
        last_balance_change_time = now
        watchdog_task = asyncio.create_task(watchdog_loop(stop_event))
        background_tasks.append(watchdog_task)

        while True:
            if float(walletStash) >= float(targetBalance):
                total_profit = float(walletStash - trueOriginalBalance)
                print(f"\n[System] TARGET REACHED ({float(walletStash):.8f}). Total Cumulative Profit: {total_profit:+.8f}. Halting.", flush=True)
                for f_path in [STATE_FILE, MASTER_STATE_FILE]:
                    if os.path.exists(f_path):
                        try:
                            os.remove(f_path)
                        except Exception:
                            pass
                return

            if reconnect_requested:
                await reconnect_api("pending reconnect flag", rerun_bet=True)

            async with bet_lock:
                current_balance = float(last_observed_balance)
                bal_check = await get_user_balance_async()

            if bal_check is not None:
                bal_check_f = float(bal_check)
                if not math.isclose(bal_check_f, current_balance, abs_tol=float(1e-9)):
                    walletStash = float(bal_check_f)
                    last_observed_balance = float(walletStash)
                    last_balance_change_time = float(time.time())
                    await place_next_bet_cycle()
            else:
                await asyncio.sleep(float(0.1))
    except ProgressionMismatchExit as exc:
        print(f"\n[System] Halting progression: {exc}", flush=True)
        save_state()
    finally:
        await _cancel_background_tasks(background_tasks, stop_event)
        await close_http_client(active_session, active_connector)


def main():
    global api_token, currency_symbol, active_client_seed, auto_rotate_interval, targetBalance

    print("=== SnowyBot WolfBet API Edition (Game Config Fixed) ===")
    api_token = pwinput.pwinput(prompt="WolfBet API Token / Bearer: ", mask="*")

    currency_input = input("Currency symbol [default: usdt]: ").strip().lower()
    if currency_input:
        currency_symbol = currency_input

    try:
        interval_input = input("Automatically rotate random seed every X bets (enter 0 to disable): ").strip()
        if interval_input:
            auto_rotate_interval = int(interval_input)
    except ValueError:
        auto_rotate_interval = 0

    seed_input = input("Initial Client Seed (leave blank to generate a random one): ").strip()
    if seed_input:
        active_client_seed = seed_input
    else:
        active_client_seed = generate_random_seed()
        print(f"[Provably Fair] Generated initial random client seed: {active_client_seed}", flush=True)

    try:
        asyncio.run(run_betting_loop())
    except KeyboardInterrupt:
        print("\n[System] Bot stopped by user. Saving final state...", flush=True)
        save_state()
        sys.exit(0)


if __name__ == "__main__":
    main()