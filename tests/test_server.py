# -*- coding: utf-8 -*-
"""서버, PC 등록, 작업 기록 시험. 임시 폴더만 쓴다.   python tests/test_server.py"""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
import pc_registry as reg                                                    # noqa: E402
import progress                                                              # noqa: E402
import server                                                                # noqa: E402
import set_register_password                                                 # noqa: E402
import settings                                                              # noqa: E402

PASSWORD = "example-pass-1"
TOKEN = {"X-Auth-Token": "test-token"}
IP = "192.0.2.10"


class ServerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = self._tmp.name
        settings.ENV_FILE = os.path.join(d, ".env")
        reg.REG_FILE = os.path.join(d, "data", "allowed_pcs.json")
        progress.DB_FILE = os.path.join(d, "data", "progress.db")
        server.LOG_FILE = os.path.join(d, "access.log")
        settings.set_line("ORDER_API_TOKEN", "test-token")
        set_register_password.main(ask=lambda _: PASSWORD)
        reg._fails.clear()
        self.web = server.app.test_client()

    def tearDown(self):
        self._tmp.cleanup()

    def get(self, path, ip=IP, headers=TOKEN):
        return self.web.get(path, headers=headers, environ_base={"REMOTE_ADDR": ip})

    def post(self, path, body, ip=IP):
        return self.web.post(path, json=body, headers=TOKEN, environ_base={"REMOTE_ADDR": ip})

    def register(self, password=PASSWORD, ip=IP):
        return self.post("/register", {"password": password, "pc": "PC-A"}, ip)

    # ---- 등록
    def test_unregistered_pc_is_refused(self):
        r = self.get("/customers")
        self.assertEqual((r.status_code, r.json["code"]), (403, "not_registered"))
        self.assertEqual(self.register().status_code, 200)
        self.assertEqual(self.get("/customers").status_code, 200)
        self.assertEqual(self.get("/customers", ip="192.0.2.11").status_code, 403)

    def test_token_is_needed_even_when_registered(self):
        self.register()
        self.assertEqual(self.get("/customers", headers={}).status_code, 401)
        self.assertEqual(self.get("/customers", headers={"X-Auth-Token": "틀림".encode().decode("latin-1")}).status_code, 401)
        self.assertEqual(self.get("/ping", headers={}).status_code, 200)

    def test_no_token_setting_refuses_everyone(self):
        self.register()
        settings.set_line("ORDER_API_TOKEN", "")
        self.assertEqual(self.get("/customers", headers={"X-Auth-Token": ""}).status_code, 401)

    def test_lock_after_five_failures_then_unlock(self):
        self.assertEqual([self.register("wrong").status_code for _ in range(5)], [403] * 4 + [423])
        self.assertEqual(self.register().status_code, 423)                         # 맞는 비밀번호도 거절
        self.assertEqual(self.register(ip="192.0.2.11").status_code, 200)          # 다른 PC는 영향 없음
        env, later = settings.load(), reg._fails[IP][2] + 1
        self.assertEqual(reg.try_register(IP, "wrong", env, now=later)[1], 403)    # 풀린 뒤에는 처음부터 센다
        self.assertEqual(reg.try_register(IP, PASSWORD, env, now=later)[1], 200)

    def test_success_resets_failures(self):
        for _ in range(4):
            self.register("wrong")
        self.register()
        self.assertEqual(self.register("wrong").status_code, 403)

    def test_password_is_never_stored_in_plain_text(self):
        self.register("wrong-secret-9")
        self.register()
        for folder, _, files in os.walk(self._tmp.name):
            for name in files:
                with open(os.path.join(folder, name), "rb") as f:
                    data = f.read()
                self.assertNotIn(PASSWORD.encode(), data, name)
                self.assertNotIn(b"wrong-secret-9", data, name)
        a, b = reg.make_hash(PASSWORD), reg.make_hash(PASSWORD)
        self.assertNotEqual(a, b)
        self.assertTrue(reg.check_hash(PASSWORD, a) and not reg.check_hash("x", a) and not reg.check_hash("x", "깨진 값"))

    def test_password_rules_keep_other_settings(self):
        before = settings.load()["ORDER_REGISTER_HASH"]
        self.assertEqual(set_register_password.main(ask=lambda _: "short"), 1)
        answers = iter(["example-pass-1", "example-pass-2"])
        self.assertEqual(set_register_password.main(ask=lambda _: next(answers)), 1)
        self.assertEqual(settings.load(), {"ORDER_API_TOKEN": "test-token", "ORDER_REGISTER_HASH": before})

    def test_remove_and_switch(self):
        self.register()
        self.assertTrue(reg.remove(IP))
        self.assertEqual(self.get("/customers").status_code, 403)
        settings.set_line("ORDER_IP_CHECK", "0")
        self.assertEqual(self.get("/customers").status_code, 200)

    # ---- 작업 기록
    def mark(self, state, pc="PC-A", step="basic", customer="900001"):
        return self.post("/progress", {"customer": customer, "step": step, "state": state, "pc": pc}).status_code

    def test_two_pcs_cannot_work_on_one_customer(self):
        self.register()
        self.assertEqual((self.mark("working"), self.mark("working", "PC-B")), (200, 409))
        self.assertEqual(self.mark("working"), 200)                                # 같은 PC는 다시 시작 가능
        self.assertEqual((self.mark("done"), self.mark("working", "PC-B")), (200, 409))
        self.assertEqual((self.mark("clear"), self.mark("working", "PC-B")), (200, 200))
        self.assertEqual(self.mark("엉뚱한 값"), 400)
        rows = {r["no"]: r["progress"] for r in self.get("/customers").json["rows"]}
        self.assertEqual(rows["900001"]["basic"]["pc"], "PC-B")

    def test_old_working_mark_expires(self):
        self.register()
        self.mark("working")
        old = datetime.datetime.now() - datetime.timedelta(minutes=progress.WORKING_EXPIRE_MIN + 1)
        con = sqlite3.connect(progress.DB_FILE)
        con.execute("UPDATE progress SET at=?", (old.strftime("%Y-%m-%d %H:%M:%S"),))
        con.commit()
        con.close()
        self.assertEqual(self.get("/customers").json["rows"][0]["progress"], {})
        self.assertEqual(self.mark("working", "PC-B"), 200)

    def test_errors_and_log(self):
        self.register()
        self.assertEqual(self.get("/customers?date=20260504").status_code, 400)
        self.assertEqual(self.get("/customers/999999").status_code, 404)
        self.assertEqual(self.get("/customers/900001").json["name"], "고객A")
        self.assertEqual(self.get("/없는주소").status_code, 404)
        settings.set_line("ORDER_CUSTOMERS", os.path.join(self._tmp.name, "없는파일.json"))
        r = self.get("/customers")
        self.assertEqual((r.status_code, r.json), (500, {"error": "처리하지 못했습니다"}))
        with open(server.LOG_FILE, encoding="utf-8") as f:
            log = f.read()
        for secret in ("900001", "고객A", PASSWORD, "test-token"):
            self.assertNotIn(secret, log)


if __name__ == "__main__":
    unittest.main()
