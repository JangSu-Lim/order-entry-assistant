# -*- coding: utf-8 -*-
"""
입력 방식 시험.   python tests/test_autofill.py
앞부분은 가짜 칸과 가짜 시계로 돌고, 뒷부분은 demo/form.html 을 브라우저에서 연다(playwright가 없으면 건너뜀).
"""
import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "client"))
import autofill                                                              # noqa: E402
from autofill import EntryStopped, Filler, PlaywrightForm, run_entry, same_value    # noqa: E402

CUSTOMER = {"no": "900001", "name": "고객A", "values": {"item1": "12", "item2": "10.5", "item3": "120"}}


class FakeForm:
    """값이 delay 초 뒤에 나타나는 화면"""

    def __init__(self, delay=0.0, stuck=(), reformat=lambda v: v):
        self.now, self.delay, self.stuck, self.reformat = 0.0, delay, stuck, reformat
        self.cells, self.writes = {}, []

    def sleep(self, sec):
        self.now += sec

    def write(self, name, value):
        self.writes.append(name)
        self.cells[name] = (self.now + self.delay, value)
        return True

    def read(self, name):
        ready, value = self.cells.get(name, (0, ""))
        return "" if name in self.stuck or self.now < ready else self.reformat(value)

    def filler(self):
        return Filler(self, sleep=self.sleep, clock=lambda: self.now)


class FakeTest(unittest.TestCase):
    def test_fast_field_does_not_wait_the_maximum(self):
        form = FakeForm()
        form.filler().fill({"a": "1", "b": "2"})
        self.assertLess(form.now, autofill.COMMIT_MAX_SEC / 2)

    def test_late_field(self):
        form = FakeForm(delay=0.5)
        self.assertEqual(form.filler().fill({"a": "1", "b": "2"}), [])
        self.assertEqual(form.writes, ["a", "b"])               # 다시 쓰지 않고 기다려서 끝냄

    def test_reformatted_value(self):
        FakeForm(reformat=lambda v: f"+{float(v):.2f}").filler().fill({"a": "12"})
        self.assertTrue(same_value("+12.00", "12") and not same_value("12.5", "12") and same_value("고객A", "고객A"))
        self.assertFalse(same_value("", "0"))

    def test_stops_at_the_field_that_never_takes_a_value(self):
        form = FakeForm(stuck=("b",))
        with self.assertRaisesRegex(EntryStopped, "b"):
            form.filler().fill({"a": "1", "b": "2", "c": "3"})
        self.assertNotIn("c", form.writes)
        self.assertEqual(form.writes.count("b"), autofill.ATTEMPTS)

    def test_empty_value_is_reported_not_typed(self):
        form = FakeForm()
        self.assertEqual(form.filler().fill({"a": "1", "b": ""}), ["b"])
        self.assertEqual(form.writes, ["a"])

    def test_cancel(self):
        filler = FakeForm().filler()
        filler.cancel.set()
        with self.assertRaises(EntryStopped):
            filler.fill({"a": "1"})


try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


@unittest.skipUnless(sync_playwright, "playwright 가 없음")
class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, query=""):
        page = self.browser.new_page()
        self.addCleanup(page.close)
        page.goto((ROOT / "demo" / "form.html").as_uri() + query)
        return page, Filler(PlaywrightForm(page), sleep=lambda s: page.wait_for_timeout(s * 1000))

    def run_with_person(self, page, filler, press=("save", "confirm")):
        """단추는 이 함수가 사람 대신 누른다. 프로그램이 눌렀는지는 누르기 직전 횟수로 확인한다."""
        events, before = [], []

        def notify(step, state, text):
            events.append((step, state))
            button = {"basic": "save", "detail": "confirm"}[step]
            if state == "wait":
                before.append(page.evaluate("({...clicks})"))
                if button in press:
                    page.click("#" + button)

        run_entry(filler, CUSTOMER, notify)
        return events, before

    def test_whole_flow_never_presses_save(self):
        page, filler = self.open("?late=200")
        events, before = self.run_with_person(page, filler)
        self.assertEqual(before, [{"save": 0, "confirm": 0}, {"save": 1, "confirm": 0}])
        self.assertEqual(page.evaluate("({...clicks})"), {"save": 1, "confirm": 1})
        self.assertEqual(page.input_value("[data-field=item1]"), "12.00")
        self.assertEqual(events, [(s, x) for s in ("basic", "detail") for x in ("working", "wait", "done")])

    def test_waits_when_person_does_not_press(self):
        page, filler = self.open()
        old, autofill.STEP_WAIT_SEC = autofill.STEP_WAIT_SEC, 1
        try:
            with self.assertRaises(EntryStopped):
                self.run_with_person(page, filler, press=())
        finally:
            autofill.STEP_WAIT_SEC = old
        self.assertEqual(page.evaluate("({...clicks})"), {"save": 0, "confirm": 0})

    def test_stuck_field_stops(self):
        page, filler = self.open("?stuck=item2")
        with self.assertRaisesRegex(EntryStopped, "item2"):
            self.run_with_person(page, filler)
        self.assertEqual(page.input_value("[data-field=item3]"), "")
        self.assertEqual(page.evaluate("clicks.confirm"), 0)

    def test_value_lost_later_stops(self):
        page, filler = self.open("?loses=item1")
        with self.assertRaisesRegex(EntryStopped, "item1"):
            self.run_with_person(page, filler)

    def test_no_button_code(self):
        """입력 모듈에는 누르는 명령이 없다."""
        with open(os.path.join(ROOT, "client", "autofill.py"), encoding="utf-8") as f:
            code = f.read()
        for word in (".click(", ".dblclick(", ".tap(", "Enter", "submit", "button"):
            self.assertNotIn(word, code)


if __name__ == "__main__":
    unittest.main()
