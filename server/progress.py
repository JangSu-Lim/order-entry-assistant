# -*- coding: utf-8 -*-
"""
작업 중·완료 기록. 두 사람이 같은 고객을 동시에 입력하지 않게 한다.
SQLite에는 고객번호·단계·상태·PC·시각만 남기고 이름과 입력값은 남기지 않는다.
"""
import datetime
import os
import sqlite3
import threading

import settings

DB_FILE = os.path.join(settings.DATA_DIR, "progress.db")
STEPS = ("basic", "detail")                 # 기본 항목 / 세부 항목
STATES = ("working", "done", "clear")
WORKING_EXPIRE_MIN = 15                     # 프로그램이 꺼져 남은 「작업 중」은 이 시간 뒤에 풀린다
_FMT = "%Y-%m-%d %H:%M:%S"
_LOCK = threading.Lock()


def _open(path):
    path = path or DB_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS progress(work_date TEXT, customer TEXT, step TEXT, state TEXT, "
                "pc TEXT, at TEXT, PRIMARY KEY(work_date, customer, step))")
    con.execute("CREATE TABLE IF NOT EXISTS progress_log(work_date TEXT, customer TEXT, step TEXT, state TEXT, "
                "pc TEXT, at TEXT)")
    return con


def _expired(at):
    age = datetime.datetime.now() - datetime.datetime.strptime(at, _FMT)
    return age.total_seconds() > WORKING_EXPIRE_MIN * 60


def get(work_date, path=None):
    """{고객번호: {단계: {state, pc, at}}}. 만료된 「작업 중」은 뺀다."""
    with _LOCK:
        con = _open(path)
        try:
            rows = con.execute("SELECT customer, step, state, pc, at FROM progress WHERE work_date=?",
                               (work_date,)).fetchall()
        finally:
            con.close()
    out = {}
    for customer, step, state, pc, at in rows:
        if not (state == "working" and _expired(at)):
            out.setdefault(customer, {})[step] = {"state": state, "pc": pc, "at": at}
    return out


def put(work_date, customer, step, state, pc, path=None):
    """work_date 는 YYYY-MM-DD. (성공 여부, 거절 이유)를 돌려준다. 다른 PC가 작업 중이거나 이미 끝난 단계는 새로 시작할 수 없다."""
    if step not in STEPS or state not in STATES or not customer or not pc:
        return False, "잘못된 값"
    key = (work_date, customer, step)
    with _LOCK:
        con = _open(path)
        try:
            cur = con.execute("SELECT state, pc, at FROM progress WHERE work_date=? AND customer=? AND step=?",
                              key).fetchone()
            if state == "working" and cur:
                if cur[0] == "done":
                    return False, "이미 완료됨"
                if cur[1] != pc and not _expired(cur[2]):
                    return False, f"{cur[1]} 작업 중"
            row = key + (state, pc, datetime.datetime.now().strftime(_FMT))
            if state == "clear":
                con.execute("DELETE FROM progress WHERE work_date=? AND customer=? AND step=?", key)
            else:
                con.execute("INSERT OR REPLACE INTO progress VALUES(?,?,?,?,?,?)", row)
            con.execute("INSERT INTO progress_log VALUES(?,?,?,?,?,?)", row)
            con.commit()
        finally:
            con.close()
    return True, ""
