"""Moving money between the bot and a player's account on the platform (Agent API documentation, 2026-01-22).

The API has no way to look a transfer up and no protection against sending it twice. So a transfer is sent ONCE, and
every answer is sorted into: sent, Refused (certainly nothing moved) or Unclear (a person must check the platform).
Everything here blocks; call it with asyncio.to_thread.
"""

import json
import logging
import threading
import urllib.error
import urllib.request

log = logging.getLogger("dogs.agent")
CURRENCY = "USD"  # the bot's balances are USD; other currencies are refused, never converted
PATH = "/global/api/UserApi/"

# Only one login per agent is valid at a time: a second signIn kills the first one's token. One caller at a time.
LOCK = threading.Lock()


class Refused(Exception):
    """Certain: no money moved."""


class NotEnough(Refused):
    """The player doesn't have that much on the platform."""


class Unclear(Exception):
    """The money may or may not have moved."""


def configured(info: dict) -> bool:
    return all(info.get(key) for key in ("agent_base_url", "agent_username", "agent_password"))


def _reason(data) -> str:
    notes = data.get("notification") if isinstance(data, dict) else None
    first = notes[0] if isinstance(notes, list) and notes else None
    return str(first.get("content") or "")[:200] if isinstance(first, dict) else ""


def _post(info: dict, name: str, body: dict, token: str = "") -> dict:
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
    req = urllib.request.Request(info["agent_base_url"].rstrip("/") + PATH + name, json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            reason = _reason(json.loads(exc.read().decode()))
        except Exception:
            reason = ""
        if 400 <= exc.code < 500 and exc.code != 408:
            raise Refused(reason or f"HTTP {exc.code}") from exc
        raise Unclear(f"HTTP {exc.code}") from exc
    if not isinstance(data, dict):
        raise Unclear("رد غير مفهوم من المنصة")
    if data.get("result") == "ex":
        raise Refused("انتهت جلسة الوكيل. هل يستخدم أحد نفس الحساب؟")
    if data.get("result") is False:
        raise Refused(_reason(data) or "رفضت المنصة الطلب")
    return data


def _sign_in(info: dict) -> str:
    result = _post(info, "signIn", {"username": info["agent_username"], "password": info["agent_password"]}).get("result")
    if not isinstance(result, dict) or not result.get("accessToken"):
        raise Refused("فشل دخول الوكيل")
    return result["accessToken"]


def _find_player(info: dict, token: str, username: str) -> str:
    """The API only has a "like" search, so the exact name is picked here."""
    size, found = 20, set()
    for start in range(0, size * 10, size):
        body = {
            "start": start, "limit": size, "isNextPage": False,
            "filter": {
                "withoutTotalCount": {"action": "=", "value": True},
                "userName": {"action": "like", "value": username, "valueLabel": username},
            },
        }
        result = _post(info, "getPlayersForCurrentAgent", body, token).get("result")
        records = (result.get("records") if isinstance(result, dict) else None) or []
        found |= {str(r["playerId"]) for r in records
                  if r.get("playerId") and str(r.get("username") or "").lower() == username.lower()}
        if len(records) < size:
            break
    if len(found) != 1:
        raise Refused(f"الحساب {username} غير موجود عند الوكيل" if not found else f"أكثر من حساب باسم {username}")
    return found.pop()


def _usd_balance(info: dict, token: str, player_id: str) -> float:
    rows = _post(info, "getPlayerBalanceById", {"playerId": player_id}, token).get("result")
    for row in rows if isinstance(rows, list) else []:
        if row.get("currencyCode") == CURRENCY:
            return float(row.get("balance") or 0)
    raise Refused("حساب اللاعب على المنصة ليس بالدولار")


def _move(info: dict, name: str, username: str, amount: float, note: str) -> dict:
    """Move money once. A negative amount takes it from the player."""
    with LOCK:
        try:  # nothing here moves money, so any failure is a certain "nothing moved"
            token = _sign_in(info)
            player_id = _find_player(info, token, username)
            before = _usd_balance(info, token, player_id)
        except Refused:
            raise
        except Exception as exc:
            raise Refused(f"تعذر الاتصال بالمنصة: {exc}") from exc
        if before + amount < 0:
            raise NotEnough(f"رصيد الحساب على المنصة {before:.2f}$ فقط")
        body = {"amount": amount, "comment": note, "playerId": player_id,
                "currencyCode": CURRENCY, "currency": CURRENCY, "moneyStatus": 5}
        try:
            data = _post(info, name, body, token)
        except Refused:
            raise
        except Exception as exc:  # timeout, dropped connection, server error: it may have gone through
            raise Unclear(f"{exc} (رصيده قبل التحويل: {before:.2f}$)") from exc
        if not isinstance(data.get("result"), dict):  # not the documented success answer
            raise Unclear(f"رد غير متوقع (رصيده قبل التحويل: {before:.2f}$)")
        return {"player_id": player_id, "before": before}


def send_to_player(info: dict, username: str, amount: float, note: str) -> dict:
    """Returns {"player_id", "before"} once the platform confirms. Raises Refused or Unclear."""
    return _move(info, "depositToPlayer", username, abs(amount), note)


def take_from_player(info: dict, username: str, amount: float, note: str) -> dict:
    """Same answers as send_to_player. The document wants a negative amount here."""
    return _move(info, "withdrawFromPlayer", username, -abs(amount), note)


def player_balance(info: dict, username: str) -> float:
    with LOCK:
        token = _sign_in(info)
        return _usd_balance(info, token, _find_player(info, token, username))


def test_connection(info: dict) -> str:
    """Signs in and reads the agent's wallet. Moves nothing."""
    with LOCK:
        token = _sign_in(info)
        wallets = _post(info, "getAgentAllWallets", {}, token).get("result")
    for row in wallets if isinstance(wallets, list) else []:
        if row.get("currencyCode") == CURRENCY:
            return str(row.get("availability") or row.get("availableWallet") or "0")
    raise Refused("لا توجد محفظة USD عند الوكيل")
