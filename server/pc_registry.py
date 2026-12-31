# -*- coding: utf-8 -*-
"""
등록된 PC만 서버를 쓰게 한다.

토큰은 모두 같은 값을 쓰므로 토큰만으로는 PC를 구분할 수 없다. 그래서 등록된 주소인지
함께 확인한다. 새 PC는 등록 비밀번호를 넣어 스스로 등록하고, 여러 번 틀리면 잠시 잠긴다.

  등록 목록    data/allowed_pcs.json. 요청마다 읽으므로 서버를 다시 시작하지 않아도 된다
  비밀번호     .env 에 PBKDF2 해시만 둔다
"""
import base64
import datetime
import hashlib
import hmac
import ipaddress
import json
import os
import secrets
import threading
import time

import settings

REG_FILE = os.path.join(settings.DATA_DIR, "allowed_pcs.json")
MAX_FAIL = 5
LOCK_SEC = 30 * 60
PBKDF2_ROUNDS = 200_000

_LOCK = threading.Lock()
_fails = {}             # 주소 -> [실패 횟수, 첫 실패 시각, 잠금이 풀리는 시각]


# ---------------- 비밀번호 ----------------
def make_hash(password, rounds=PBKDF2_ROUNDS):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return "$".join(("pbkdf2", str(rounds), base64.b64encode(salt).decode(), base64.b64encode(digest).decode()))


def check_hash(password, stored):
    try:
        name, rounds, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt), int(rounds))
        return name == "pbkdf2" and hmac.compare_digest(got, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


# ---------------- 등록 목록 ----------------
def load(path=None):
    try:
        with open(path or REG_FILE, encoding="utf-8") as f:
            return [p for p in json.load(f)["pcs"] if p.get("ip")]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _save(pcs, path=None):
    path = path or REG_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"pcs": pcs}, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)       # 쓰는 도중에 멈춰도 목록이 깨지지 않는다


def add(ip, pc="", by="", path=None):
    ip = str(ipaddress.ip_address(ip))
    with _LOCK:
        pcs = [p for p in load(path) if p["ip"] != ip]
        pcs.append({"ip": ip, "pc": pc[:40], "by": by, "at": f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}"})
        _save(pcs, path)


def remove(ip, path=None):
    with _LOCK:
        pcs = load(path)
        left = [p for p in pcs if p["ip"] != ip]
        if len(left) == len(pcs):
            return False
        _save(left, path)
        return True


# ---------------- 판정 ----------------
def check_enabled(env):
    """설정이 없으면 켜진 것으로 본다. 끄려면 0을 적는다."""
    return env.get("ORDER_IP_CHECK", "1").lower() not in ("0", "off", "false", "no")


def fixed_ips(env):
    return {ip.strip() for ip in env.get("ORDER_ALLOWED_IPS", "").split(",") if ip.strip()}


def is_allowed(ip, env, path=None):
    return not check_enabled(env) or ip in fixed_ips(env) or any(p["ip"] == ip for p in load(path))


def try_register(ip, password, env, pc="", path=None, now=None):
    """(성공 여부, HTTP 상태 코드, 안내 문구)"""
    now = time.time() if now is None else now
    stored = env.get("ORDER_REGISTER_HASH", "")
    if not stored:
        return False, 503, "서버에 등록 비밀번호가 없습니다"
    with _LOCK:
        count, first, until = _fails.get(ip, (0, now, 0))
        if until > now:
            return False, 423, f"잠겨 있습니다. {int(until - now) // 60 + 1}분 뒤 다시 시도하세요"
        if now - first > LOCK_SEC:
            count, first = 0, now
        if not check_hash(password, stored):
            count += 1
            if count >= MAX_FAIL:
                _fails[ip] = (0, now, now + LOCK_SEC)
                return False, 423, f"{MAX_FAIL}번 틀려 {LOCK_SEC // 60}분 동안 잠겼습니다"
            _fails[ip] = (count, first, 0)
            return False, 403, f"비밀번호가 틀렸습니다 (남은 횟수 {MAX_FAIL - count})"
        _fails.pop(ip, None)
    add(ip, pc, by="비밀번호 등록", path=path)
    return True, 200, "등록되었습니다"
