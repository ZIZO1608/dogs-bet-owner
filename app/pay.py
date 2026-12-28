"""How players pay and get paid. Each bot has its own accounts; a method without an account is not offered.

The panel counts in NPS (new Syrian pounds). The market rate (syp_rate) comes in old pounds: 1 NPS = 100 of them.
Only ShamCash payments can be checked automatically. The others wait for a person.
"""

import math
import re

OLD_PER_NPS = 100
OLD_RATE_MIN = 1000  # a dollar costs thousands of old pounds; a smaller number means the rate source changed its unit

# method -> (name, what the player pays in)
METHODS = {"shamcash": ("ShamCash", "NPS"), "syriatel": ("Syriatel Cash", "NPS"), "whish": ("Whish Money", "USD"), "usdt": ("USDT", "USDT")}
SHAMCASH = ("shamcash_secret1", "shamcash_secret2", "shamcash_secret3")
USDT_NETWORKS = {"TRC20": re.compile(r"T[1-9A-HJ-NP-Za-km-z]{33}"), "BEP20": re.compile(r"0x[0-9a-fA-F]{40}")}


def nps_per_dollar(info: dict) -> float:
    """0 when the rate is missing or makes no sense: nothing in dollars can be worked out then."""
    try:
        rate = float(info.get("syp_rate") or 0)
    except (TypeError, ValueError):
        return 0.0
    return rate / OLD_PER_NPS if math.isfinite(rate) and rate >= OLD_RATE_MIN else 0.0


def accounts(info: dict, method: str) -> list[str]:
    """Where the player sends the money."""
    keys = {"shamcash": SHAMCASH, "syriatel": ("syriatel_account",), "whish": ("whish_account",), "usdt": ("usdt_address",)}[method]
    return [value for value in (str(info.get(key) or "").strip() for key in keys) if value]


def offered(info: dict) -> list[str]:
    return [method for method in METHODS if accounts(info, method)]


def network(info: dict) -> str:
    chosen = info.get("usdt_network")
    return chosen if chosen in USDT_NETWORKS else "TRC20"


def usdt_address_ok(net: str, address: str) -> bool:
    return bool(USDT_NETWORKS[net].fullmatch(address))


def label(method: str | None, net: str = "") -> str:
    name = METHODS.get(method or "shamcash", (str(method),))[0]
    return f"{name} ({net})" if method == "usdt" and net else name


def in_method(info: dict, method: str, amount: float) -> dict:
    """The same money in what the method uses, fixed now because the rate may change later. Empty without a usable rate."""
    code = METHODS[method][1]
    if code == "NPS":
        value = round(amount, 2)
    else:
        rate = nps_per_dollar(info)
        value = round(amount / rate, 2) if rate else 0
    if value <= 0:
        return {}
    return {"method": method, "pay_amount": value, "pay_currency": code, **({"network": network(info)} if method == "usdt" else {})}
