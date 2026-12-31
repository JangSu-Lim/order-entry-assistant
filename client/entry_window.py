# -*- coding: utf-8 -*-
"""
입력하는 사람이 쓰는 창 (예시). 고객을 골라 [입력 시작]을 누르면 가짜 입력 화면(demo/form.html)을 채운다.
    python entry_window.py
필요: PySide6, playwright (브라우저 설치: playwright install chromium)
"""
import os
import pathlib
import queue
import socket
import sys
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from api_client import Api, ApiError
from autofill import EntryStopped, Filler, PlaywrightForm, run_entry

FORM_URL = (pathlib.Path(__file__).resolve().parent.parent / "demo" / "form.html").as_uri()
PC = socket.gethostname()
MARK = {"working": "작업 중", "done": "완료"}


class Worker(QObject, threading.Thread):
    """브라우저는 만든 스레드에서만 쓸 수 있어 작업 스레드 하나가 맡는다."""
    message = Signal(str)
    finished = Signal()

    def __init__(self, api):
        QObject.__init__(self)
        threading.Thread.__init__(self, daemon=True)
        self.api, self.jobs, self.cancel = api, queue.Queue(), threading.Event()

    def run(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = page = None
            while True:
                no = self.jobs.get()
                self.cancel.clear()
                try:
                    if browser is None or not browser.is_connected():
                        browser = p.chromium.launch(headless=False)
                        page = None
                    if page is None or page.is_closed():
                        page = browser.new_page()
                    page.goto(FORM_URL)
                    self.enter(page, no)
                except (EntryStopped, ApiError) as e:
                    self.message.emit(str(e))
                except Exception as e:
                    self.message.emit(f"입력하지 못했습니다 ({type(e).__name__})")
                self.finished.emit()

    def enter(self, page, no):
        open_step = []                      # 「작업 중」으로 남아 있는 단계

        def notify(step, state, text):
            self.message.emit(text)
            if state in ("working", "done"):
                self.api.progress(no, step, state, PC)
                open_step[:] = [step] if state == "working" else []

        try:
            run_entry(Filler(PlaywrightForm(page), sleep=lambda s: page.wait_for_timeout(s * 1000),
                             cancel=self.cancel), self.api.customer(no), notify)
        except Exception:
            for step in open_step:          # 멈추면 다른 사람이 이어서 할 수 있게 표시를 지운다
                self.api.progress(no, step, "clear", PC)
            raise


class Window(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.setWindowTitle("주문 입력 도우미 (예시)")
        self.resize(420, 420)
        self.list = QListWidget()
        self.status = QLabel("고객을 고르고 [입력 시작]을 누르세요")
        self.status.setWordWrap(True)
        self.start_btn, self.stop_btn, self.reload_btn = map(QPushButton, ("입력 시작", "중지", "새로고침"))
        self.stop_btn.setEnabled(False)
        row = QHBoxLayout()
        for b in (self.start_btn, self.stop_btn, self.reload_btn):
            row.addWidget(b)
        box = QVBoxLayout(self)
        box.addWidget(self.list)
        box.addLayout(row)
        box.addWidget(self.status)
        box.addWidget(QLabel("[저장]과 [확정]은 프로그램이 누르지 않습니다. 직접 누르세요."))

        self.worker = Worker(api)
        self.worker.message.connect(self.status.setText)
        self.worker.finished.connect(self.on_finished)
        self.start_btn.clicked.connect(self.start)
        self.stop_btn.clicked.connect(self.worker.cancel.set)
        self.reload_btn.clicked.connect(self.reload)

    def reload(self):
        try:
            rows = self.api.customers()
        except ApiError as e:
            if e.code == "not_registered":
                return self.register()
            self.status.setText(str(e))
            return
        self.list.clear()
        for r in rows:
            marks = " / ".join(f"{'기본' if s == 'basic' else '세부'} {MARK[p['state']]}" for s, p in r["progress"].items())
            item = QListWidgetItem(f"{r['no']}  {r['name']}   {marks}")
            item.setData(Qt.UserRole, r["no"])
            self.list.addItem(item)

    def register(self):
        text, ok = QInputDialog.getText(self, "이 PC 등록", "등록되지 않은 PC입니다. 등록 비밀번호:", QLineEdit.Password)
        if not ok:
            self.status.setText("등록되지 않은 PC입니다. [새로고침]을 누르면 다시 등록할 수 있습니다")
            return
        try:
            self.api.register(text, PC)
        except ApiError as e:
            QMessageBox.warning(self, "이 PC 등록", str(e))
            return
        self.reload()

    def start(self):
        item = self.list.currentItem()
        if item is None:
            self.status.setText("먼저 고객을 고르세요")
            return
        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        if not self.worker.is_alive():
            self.worker.start()
        self.worker.jobs.put(item.data(Qt.UserRole))

    def on_finished(self):
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.reload()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    token = os.environ.get("ORDER_API_TOKEN")
    if not token:
        QMessageBox.critical(None, "설정", "환경변수 ORDER_API_TOKEN 이 없습니다.")
        sys.exit(1)
    window = Window(Api(os.environ.get("ORDER_SERVER", "http://127.0.0.1:8700"), token))
    window.show()
    window.reload()
    sys.exit(app.exec())
