# -*- coding: utf-8 -*-
"""
등록 PC 관리. 서버 PC에서만 실행한다. 서버를 다시 시작하지 않아도 된다.
  python pc_admin.py                  등록 목록과 설정 상태
  python pc_admin.py add 주소 [이름]    직접 등록
  python pc_admin.py remove 주소       삭제
  python pc_admin.py on | off         등록된 PC만 허용 켜기 / 끄기
"""
import sys

import pc_registry as reg
import settings


def show():
    env = settings.load()
    print(f"등록된 PC만 허용: {'켜짐' if reg.check_enabled(env) else '꺼짐'}")
    print(f"등록 비밀번호   : {'설정됨' if env.get('ORDER_REGISTER_HASH') else '없음'}")
    print(f"항상 허용       : {', '.join(sorted(reg.fixed_ips(env))) or '없음'}")
    pcs = reg.load()
    print(f"등록 PC         : {len(pcs)}대")
    for p in pcs:
        print(f"  {p['ip']:<16} {p.get('pc', ''):<20} {p.get('at', '')}  ({p.get('by', '')})")


def main(args):
    if not args:
        pass
    elif args[0] == "add" and len(args) in (2, 3):
        try:
            reg.add(args[1], pc=args[2] if len(args) == 3 else "", by="직접 등록")
        except ValueError:
            print("주소 형식이 아닙니다")
            return 1
    elif args[0] == "remove" and len(args) == 2:
        print("삭제했습니다" if reg.remove(args[1]) else "목록에 없습니다")
    elif args in (["on"], ["off"]):
        settings.set_line("ORDER_IP_CHECK", "1" if args == ["on"] else "0")
    else:
        print(__doc__)
        return 1
    show()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
