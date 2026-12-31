# -*- coding: utf-8 -*-
"""
입력 도구가 부르는 작은 서버. 고객 목록은 JSON 파일에서 읽는 예시다.

  GET  /ping                 연결 확인 (토큰 불필요)
  GET  /customers?date=      고객 목록과 작업 중·완료 표시
  GET  /customers/<번호>      입력할 값
  POST /progress             {date, customer, step, state, pc}
  POST /register             {password, pc}   새 PC 등록

/ping 말고는 모두 X-Auth-Token 헤더가 필요하고, /register 말고는 등록된 PC여야 한다.
실행: python server.py   (필요: Flask)
"""
import datetime
import hmac
import json
import logging
import os

from flask import Flask, jsonify, request

import pc_registry as reg
import progress
import settings

HOST = os.environ.get("ORDER_HOST", "127.0.0.1")
PORT = int(os.environ.get("ORDER_PORT", "8700"))
LOG_FILE = os.path.join(settings.BASE, "server_access.log")

app = Flask(__name__)
app.json.ensure_ascii = False


def log(text):
    """요청 종류와 건수만 남긴다. 고객번호, 이름, 비밀번호는 남기지 않는다."""
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}\t{request.remote_addr}\t{text}"
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fail(status, message, **extra):
    log(f"{request.method} {request.endpoint} {status}")
    return jsonify(error=message, **extra), status


@app.before_request
def guard():
    if request.endpoint in ("ping", None):
        return None
    env = settings.load()
    if request.endpoint != "register" and not reg.is_allowed(request.remote_addr, env):
        return fail(403, "등록되지 않은 PC입니다", code="not_registered")
    token = env.get("ORDER_API_TOKEN", "")
    given = request.headers.get("X-Auth-Token", "")
    if not token or not hmac.compare_digest(given.encode(), token.encode()):
        return fail(401, "인증에 실패했습니다")
    return None


def customers():
    path = settings.load().get("ORDER_CUSTOMERS") or os.path.join(settings.BASE, "customers.example.json")
    with open(path, encoding="utf-8") as f:
        return {c["no"]: c for c in json.load(f)["customers"]}


def date_arg(value):
    day = datetime.datetime.strptime(value, "%Y-%m-%d").date() if value else datetime.date.today()
    return day.isoformat()


@app.errorhandler(Exception)
def on_error(e):
    """오류 내용은 서버 기록에만 남기고 화면에는 일반 문구를 보낸다."""
    code = getattr(e, "code", 500)
    if code == 500:
        log(f"ERROR {request.endpoint} {type(e).__name__}")
        return jsonify(error="처리하지 못했습니다"), 500
    return jsonify(error="요청을 처리할 수 없습니다"), code


@app.get("/ping")
def ping():
    return jsonify(ok=True)


@app.get("/customers")
def customer_list():
    try:
        day = date_arg(request.args.get("date"))
    except ValueError:
        return fail(400, "날짜 형식은 YYYY-MM-DD 입니다")
    marks = progress.get(day)
    rows = [{"no": c["no"], "name": c["name"], "progress": marks.get(c["no"], {})} for c in customers().values()]
    log(f"GET customers {len(rows)}건")
    return jsonify(date=day, rows=rows)


@app.get("/customers/<no>")
def customer_one(no):
    found = customers().get(no)
    if not found:
        return fail(404, "고객이 없습니다")
    log("GET customer")
    return jsonify(found)


@app.post("/progress")
def set_progress():
    body = request.get_json(silent=True) or {}
    try:
        ok, why = progress.put(date_arg(body.get("date")), str(body.get("customer") or ""), body.get("step"),
                               body.get("state"), str(body.get("pc") or "")[:40])
    except ValueError:
        return fail(400, "날짜 형식은 YYYY-MM-DD 입니다")
    if not ok:
        return fail(400 if why == "잘못된 값" else 409, why)
    log(f"POST progress {body['step']} {body['state']}")
    return jsonify(ok=True)


@app.post("/register")
def register():
    body = request.get_json(silent=True) or {}
    ok, code, message = reg.try_register(request.remote_addr, str(body.get("password") or ""), settings.load(),
                                         pc=str(body.get("pc") or ""))
    if not ok:
        return fail(code, message)
    log("REGISTER OK")
    return jsonify(ok=True, message=message)


if __name__ == "__main__":
    if not settings.load().get("ORDER_API_TOKEN"):
        raise SystemExit(".env 에 ORDER_API_TOKEN 을 먼저 정하세요")
    logging.getLogger("werkzeug").setLevel(logging.ERROR)       # 기본 기록에는 고객번호가 든 주소가 나온다
    print(f"서버 시작: http://{HOST}:{PORT}  (끝내려면 Ctrl+C)")
    app.run(host=HOST, port=PORT, threaded=True)
