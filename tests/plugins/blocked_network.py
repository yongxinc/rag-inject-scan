"""pytest 外掛：讓所有對外連線都失敗。只給 test_guards.py 以 `-p blocked_network` 載入。"""

import socket


def _refuse(*_args, **_kwargs):
    raise ConnectionRefusedError("blocked_network")


def pytest_configure():
    socket.create_connection = _refuse
