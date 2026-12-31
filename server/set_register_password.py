# -*- coding: utf-8 -*-
"""
등록 비밀번호 정하기. 입력한 글자는 화면에 보이지 않고 .env 에는 해시만 저장한다.
  python set_register_password.py
"""
import getpass
import sys

import pc_registry as reg
import settings

MIN_LEN = 8


def main(ask=getpass.getpass):
    first = ask(f"새 등록 비밀번호 ({MIN_LEN}자 이상): ")
    if len(first) < MIN_LEN:
        print(f"{MIN_LEN}자 이상으로 정하세요")
        return 1
    if first != ask("한 번 더: "):
        print("두 번 입력한 값이 다릅니다")
        return 1
    settings.set_line("ORDER_REGISTER_HASH", reg.make_hash(first))
    print("저장했습니다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
