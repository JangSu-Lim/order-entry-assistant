# -*- coding: utf-8 -*-
"""
입력칸을 채우고, 값이 실제로 들어간 것을 확인한 뒤 다음 칸으로 넘어간다.

웹 화면은 값을 받은 뒤 서식을 바꾸거나 칸을 다시 그리기도 한다. 정해진 시간을 무조건 기다리면
빠를 때는 시간을 버리고 느릴 때는 놓친다. 그래서 값을 되읽어 두 번 연속 같으면 끝난 것으로 본다.

저장과 확정은 사람이 누른다. 이 모듈에는 단추를 누르는 기능이 없고, 화면이 다음 단계로
넘어갔는지만 지켜본다.
"""
import threading
import time

POLL_SEC = 0.06             # 되읽는 간격
COMMIT_MAX_SEC = 0.8        # 한 칸을 기다리는 최대 시간
ATTEMPTS = 2                # 한 칸에 다시 써 보는 횟수
STEP_WAIT_SEC = 15 * 60     # 사람이 단추를 누를 때까지 기다리는 최대 시간


class EntryStopped(Exception):
    """더 진행하면 안 되는 상황. 사용자에게 보여 줄 문구를 담는다."""


def same_value(got, want):
    """화면이 12를 +12.00으로 바꿔도 같은 값으로 본다. 숫자가 아니면 글자로 비교한다."""
    got, want = str(got).strip(), str(want).strip()
    try:
        return abs(float(got) - float(want)) < 1e-6
    except ValueError:
        return got == want


class Filler:
    """form 은 write(칸, 값), read(칸), step() 을 가진 화면이다."""

    def __init__(self, form, sleep=time.sleep, clock=time.monotonic, cancel=None):
        self.form, self.sleep, self.clock = form, sleep, clock
        self.cancel = cancel or threading.Event()

    def _pause(self, sec=POLL_SEC):
        if self.cancel.is_set():
            raise EntryStopped("중지했습니다")
        self.sleep(sec)

    def _committed(self, name, value):
        last, end = None, self.clock() + COMMIT_MAX_SEC
        while self.clock() < end:
            self._pause()
            got = self.form.read(name)
            if got is not None and same_value(got, value):
                if got == last:
                    return True
                last = got
            else:
                last = None
        return False

    def fill(self, values):
        """모두 들어가면 빈 값이라 건너뛴 칸을 돌려준다. 한 칸이라도 안 들어가면 그 자리에서 멈춘다."""
        todo = {k: v for k, v in values.items() if str(v).strip()}
        for name, value in todo.items():
            for _ in range(ATTEMPTS):
                self._pause(0)
                if self.form.write(name, value) and self._committed(name, value):
                    break
            else:
                raise EntryStopped(f"「{name}」 칸에 값이 들어가지 않아 멈췄습니다. 직접 확인하세요")
        for name, value in todo.items():        # 뒤 칸을 채우는 동안 앞 칸이 지워졌는지 다시 본다
            got = self.form.read(name)
            if got is None or not same_value(got, value):
                raise EntryStopped(f"「{name}」 칸의 값이 바뀌어 멈췄습니다. 직접 확인하세요")
        return [k for k in values if k not in todo]

    def wait_step(self, step):
        """사람이 단추를 눌러 화면이 바뀔 때까지 기다린다."""
        end = self.clock() + STEP_WAIT_SEC
        while self.clock() < end:
            if self.form.step() == step:
                return
            self._pause(0.3)
        raise EntryStopped("다음 화면을 기다리다 시간이 지났습니다. 다시 시작하세요")


def run_entry(filler, customer, notify):
    """기본 항목 → (사람이 저장) → 세부 항목 → (사람이 확정). notify(단계, 상태, 문구)로 알린다."""
    if filler.form.step() != "basic":
        raise EntryStopped("첫 화면이 아닙니다. 화면을 새로 연 뒤 다시 시작하세요")
    notify("basic", "working", "기본 항목 입력 중")
    filler.fill({"no": customer["no"], "name": customer["name"]})
    notify("basic", "wait", "내용을 확인하고 [저장]을 누르세요")
    filler.wait_step("detail")
    notify("basic", "done", "저장 확인")

    notify("detail", "working", "세부 항목 입력 중")
    empty = filler.fill(customer["values"])
    note = f" (빈 값: {', '.join(empty)} — 직접 입력)" if empty else ""
    notify("detail", "wait", "내용을 확인하고 [확정]을 누르세요" + note)
    filler.wait_step("done")
    notify("detail", "done", "확정 확인")


class PlaywrightForm:
    """data-field 가 붙은 입력칸만 다룬다. 다른 화면에 맞추려면 이 클래스만 바꾼다."""

    TIMEOUT = 3000

    def __init__(self, page):
        self.page = page

    def _input(self, name):
        return self.page.locator(f'input[data-field="{name}"]')

    def write(self, name, value):
        box = self._input(name)
        if box.count() != 1 or not box.is_editable(timeout=self.TIMEOUT):
            return False
        box.fill("", timeout=self.TIMEOUT)
        box.press_sequentially(str(value), delay=15, timeout=self.TIMEOUT)
        box.press("Tab", timeout=self.TIMEOUT)
        return True

    def read(self, name):
        try:
            return self._input(name).input_value(timeout=self.TIMEOUT)
        except Exception:
            return None                 # 칸을 다시 그리는 중이면 다음에 다시 읽는다

    def step(self):
        return self.page.evaluate("document.body.dataset.step")
