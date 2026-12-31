# -*- coding: utf-8 -*-
"""서버 호출. 표준 라이브러리만 쓴다."""
import json
import urllib.error
import urllib.parse
import urllib.request


class ApiError(Exception):
    """사용자에게 그대로 보여 줄 수 있는 문구를 담는다."""

    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status, self.code = status, code


class Api:
    def __init__(self, base_url, token, timeout=10):
        self.base, self.token, self.timeout = base_url.rstrip("/"), token, timeout

    def _call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"X-Auth-Token": self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                info = json.load(e)
            except ValueError:
                info = {}
            raise ApiError(info.get("error") or f"서버 오류 ({e.code})", e.code, info.get("code")) from None
        except OSError:
            raise ApiError("서버에 연결할 수 없습니다") from None

    def customers(self, date=""):
        return self._call("GET", "/customers?" + urllib.parse.urlencode({"date": date}))["rows"]

    def customer(self, no):
        return self._call("GET", "/customers/" + urllib.parse.quote(no, safe=""))

    def progress(self, customer, step, state, pc, date=""):
        self._call("POST", "/progress", {"customer": customer, "step": step, "state": state, "pc": pc, "date": date})

    def register(self, password, pc):
        self._call("POST", "/register", {"password": password, "pc": pc})
