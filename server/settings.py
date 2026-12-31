# -*- coding: utf-8 -*-
"""server/.env 읽기와 한 줄 바꾸기. 환경변수에 같은 이름이 있으면 환경변수를 쓴다."""
import os

BASE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(BASE, ".env")
DATA_DIR = os.path.join(BASE, "data")
KEYS = ("ORDER_API_TOKEN", "ORDER_IP_CHECK", "ORDER_ALLOWED_IPS", "ORDER_REGISTER_HASH", "ORDER_CUSTOMERS")


def _lines(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:         # 메모장이 BOM을 붙여 저장해도 읽는다
        return f.read().splitlines()


def load(path=None):
    env = {}
    for line in _lines(path or ENV_FILE):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    env.update({k: os.environ[k] for k in KEYS if os.environ.get(k)})
    return env


def set_line(key, value, path=None):
    """한 항목만 바꾸고 나머지 줄은 그대로 둔다."""
    path = path or ENV_FILE
    kept = [line for line in _lines(path) if line.split("=", 1)[0].strip() != key]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(kept + [f"{key}={value}"]) + "\n")
    os.replace(tmp, path)
