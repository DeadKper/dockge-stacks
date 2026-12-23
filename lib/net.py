"""TCP reachability + wait helpers."""
import socket
import sys
import time


def port_open(host, port, timeout=2):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_port(host, port, secs=60, what=None):
    for _ in range(max(1, secs // 2)):
        if port_open(host, port):
            return
        time.sleep(2)
    sys.exit(f"{what or f'{host}:{port}'} not reachable after {secs}s")
