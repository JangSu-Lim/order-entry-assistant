# order-entry-assistant — 주문 입력 도우미 예시

웹 화면에 같은 값을 옮겨 적는 일을 돕는 도구의 **뼈대와 예시**입니다.
값을 대신 채우되, 저장과 확정은 사람이 누르게 하는 흐름을 보여 줍니다.

특정 서비스의 화면을 조작하는 코드는 들어 있지 않습니다. 함께 넣은 가짜 입력 화면(`demo/form.html`)에서만 돌며, 고객 이름과 번호도 모두 가짜입니다.

## 기능

- **값이 들어간 것을 확인하고 다음 칸으로** 넘어감. 정해진 시간을 무조건 기다리지 않음
- 값이 끝내 들어가지 않거나 나중에 지워지면 **그 자리에서 멈추고** 알림
- [저장]과 [확정]은 **프로그램이 누르지 않음**. 사람이 누르면 다음 단계로 이어서 입력
- 두 사람이 같은 고객을 동시에 입력하지 않도록 「작업 중」 표시. 15분이 지나면 저절로 풀림
- **등록된 PC만** 서버를 사용. 새 PC는 등록 비밀번호로 등록하고, 5번 틀리면 30분 동안 잠김

## 구조

| 파일 | 역할 |
|---|---|
| `server/server.py` | 고객 목록과 작업 기록을 주는 작은 서버(Flask) |
| `server/pc_registry.py` | 등록된 PC 확인, 등록 비밀번호 해시, 잠금 |
| `server/pc_admin.py` | 등록 PC 목록 보기·추가·삭제 |
| `server/set_register_password.py` | 등록 비밀번호 정하기 |
| `server/progress.py` | 작업 중·완료 기록(SQLite) |
| `server/settings.py` | `.env` 읽기와 쓰기 |
| `server/customers.example.json` | 가짜 고객 목록 |
| `client/entry_window.py` | 입력하는 사람이 쓰는 창(PySide6) |
| `client/autofill.py` | 칸 채우기와 확인. 화면을 다루는 부분은 `PlaywrightForm` 하나 |
| `client/api_client.py` | 서버 호출 |
| `demo/form.html` | 가짜 입력 화면 |
| `tests/` | 시험 |

```
고객 목록(JSON) ── server.py ── entry_window.py ── autofill.py ── demo/form.html
                      └ 등록된 PC 확인, 작업 중·완료 기록             └ [저장]·[확정]은 사람이
```

## 준비

Python 3.9 이상이 필요합니다.

```bat
pip install -r requirements.txt
playwright install chromium
```

## 실행

1. 서버를 준비합니다. `ORDER_API_TOKEN`에 길고 무작위인 값을 넣습니다.
   ```bat
   cd server
   copy .env.example .env
   python set_register_password.py
   python server.py
   ```
2. 다른 창에서 입력 도구를 켭니다. 토큰은 서버와 같은 값입니다.
   ```bat
   cd client
   set ORDER_API_TOKEN=서버와_같은_값
   python entry_window.py
   ```
3. 고객을 고르고 [입력 시작]을 누릅니다. 가짜 입력 화면이 열리고 기본 항목이 채워집니다.
4. 내용을 확인하고 화면의 [저장]을 직접 누릅니다. 세부 항목이 이어서 채워집니다.
5. 다시 확인하고 [확정]을 직접 누릅니다.

## 설정 (`server/.env`)

| 항목 | 뜻 |
|---|---|
| `ORDER_API_TOKEN` | 도구와 서버가 함께 쓰는 토큰. 비어 있으면 서버가 시작되지 않음 |
| `ORDER_IP_CHECK` | 등록된 PC만 허용. `1` 켜기, `0` 끄기. 없으면 켜짐 |
| `ORDER_ALLOWED_IPS` | 등록하지 않아도 항상 허용할 주소(쉼표로 구분) |
| `ORDER_CUSTOMERS` | 고객 목록 파일. 비우면 가짜 목록 |
| `ORDER_REGISTER_HASH` | 등록 비밀번호의 해시. `set_register_password.py`가 넣음 |

환경변수 `ORDER_HOST`(기본 `127.0.0.1`), `ORDER_PORT`(기본 `8700`)로 서버 주소를, 도구 쪽은 `ORDER_SERVER`로 접속할 주소를 바꿉니다.

`.env`와 등록 목록은 요청마다 다시 읽으므로 바꾼 뒤 서버를 다시 시작하지 않아도 됩니다.

### 등록 PC 관리

```bat
python pc_admin.py
python pc_admin.py add 192.0.2.10 PC-A
python pc_admin.py remove 192.0.2.10
```

## 다른 화면에 맞추려면

`autofill.py`의 `PlaywrightForm`처럼 `write(칸, 값)`, `read(칸)`, `step()`을 가진 클래스를 만들어 바꿔 끼웁니다.
**남의 서비스에 쓰기 전에 그 서비스의 이용약관이 자동 입력을 허용하는지 먼저 확인하세요.**

## 시험

```bat
python tests\test_server.py
python tests\test_autofill.py
```

브라우저를 쓰는 시험은 `playwright`가 없으면 건너뜁니다.

## 한계

- 시험용 예시입니다. 서버와 도구 사이의 통신은 암호화하지 않으므로 믿을 수 있는 내부망에서만 쓰세요.
- PC는 주소로 구분합니다. 주소가 바뀌는 환경에서는 다시 등록해야 합니다.
- 입력값이 맞는지는 판단하지 않습니다. 저장 전에 사람이 확인해야 합니다.
