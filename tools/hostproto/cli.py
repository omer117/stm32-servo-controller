"""Command line client.

    python -m tools.hostproto --serial COM3 ping
    python -m tools.hostproto --serial COM3 set-angle 90
    python -m tools.hostproto --sim get-status          (firmware simulator, no board)

Exit code: 0 STATUS_OK, 1 the device returned an error status, 2 no usable response.
Each run is one process: after a timeout, run "recover" before the next request.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from . import frames
from .client import HostClient, ProtocolError


def byte_value(text: str) -> int:
    value = int(text, 0)
    if not 0 <= value <= 255:
        raise argparse.ArgumentTypeError(f"{value} does not fit one byte")
    return value


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="python -m tools.hostproto", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    link = ap.add_mutually_exclusive_group()
    link.add_argument("--serial", default="COM3", help="ST-LINK virtual COM port (default COM3)")
    link.add_argument("--sim", action="store_true", help="use the firmware simulator")
    sub = ap.add_subparsers(dest="command", required=True)
    for name in ("ping", "get-angle", "get-status", "recover"):
        sub.add_parser(name)
    sub.add_parser("set-angle").add_argument("angle", type=byte_value)
    limits = sub.add_parser("set-limits")
    limits.add_argument("low", type=byte_value)
    limits.add_argument("high", type=byte_value)
    return ap


def execute(client: HostClient, args) -> int:
    if args.command == "recover":
        client.recover()
        print("recovered: PING answered")
        return 0
    if args.command == "get-angle":
        print(f"angle: {client.get_angle()}")
        return 0
    if args.command == "get-status":
        s = client.get_status()
        print(f"limits: {s.min_angle}..{s.max_angle}  dropped bytes: {s.dropped_bytes}  "
              f"UART errors: {s.uart_errors}")
        return 0
    if args.command == "ping":
        status = client.ping()
    elif args.command == "set-angle":
        status = client.set_angle(args.angle)
    else:
        status = client.set_limits(args.low, args.high)
    print(f"status: {frames.STATUS_NAMES.get(status, status)}")
    return 0 if status == frames.STATUS_OK else 1


def run(argv=None, transport=None) -> int:
    args = parser().parse_args(argv)
    device = None
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            if transport is None and args.sim:
                from . import sim
                root = Path(__file__).resolve().parents[2]
                transport = device = sim.SimTransport(sim.build(root, Path(tmp)))
            elif transport is None:
                from .transport import SerialTransport
                transport = device = SerialTransport(args.serial)
            try:
                return execute(HostClient(transport), args)
            finally:
                if device is not None:
                    device.close()
    except (ProtocolError, OSError, RuntimeError) as exc:
        print(f"error: {exc}")
        return 2


def main() -> None:
    sys.exit(run())
