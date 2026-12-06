"""Holdout seeds derived from a private secret.

``python -m instance_factory seeds --secret-file F --family ID --release 2026-11 --count 8``
prints seeds that only holders of the secret can reproduce. Publish the
generator and public seeds; keep holdout instances with evaluators. A release
label lets an evaluation use batches created after a model's training cutoff.
Seeds are 31-bit, so this protects against accidental training exposure, not
against a determined search over all seeds.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
from pathlib import Path


def derive(secret: bytes, family: str, release: str, count: int) -> list[int]:
    if len(secret) < 16:
        raise ValueError("The holdout secret must contain at least 16 bytes")
    if not 1 <= count <= 4096:
        raise ValueError("count must be between 1 and 4096")
    seeds, index = [], 0
    while len(seeds) < count:
        # The message's prefix is fixed: another prefix would derive other seeds from the same secret.
        digest = hmac.new(secret, f"stratum-holdout|{family}|{release}|{index}".encode(), hashlib.sha256).digest()
        seed = int.from_bytes(digest[:4], "big") & 0x7FFFFFFF
        if seed not in seeds:
            seeds.append(seed)
        index += 1
    return seeds


def read_secret(path: Path) -> bytes:
    mode = path.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise ValueError(f"{path} is readable by group or others; run chmod 600 {path}")
    return path.read_bytes().strip()


def main(argv: list[str]) -> None:
    parser = argparse.ArgumentParser(prog="instance_factory seeds", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--secret-file", type=Path, required=True, help="Private file; never commit it")
    parser.add_argument("--init", action="store_true", help="Create a new random secret file (mode 600)")
    parser.add_argument("--family", help="Generator family identifier")
    parser.add_argument("--release", help="Release label, e.g. 2026-11")
    parser.add_argument("--count", type=int, default=8)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.init:
        if args.secret_file.exists():
            parser.error(f"{args.secret_file} already exists")
        descriptor = os.open(args.secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as handle:
            handle.write(secrets.token_hex(32) + "\n")
        print(f"Created {args.secret_file}")
        return
    if not args.family or not args.release or not re.fullmatch(r"[A-Za-z0-9._-]{1,40}", args.release):
        parser.error("--family and a simple --release label are required")
    try:
        values = derive(read_secret(args.secret_file), args.family, args.release, args.count)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps({"family": args.family, "release": args.release, "seeds": values}) if args.json
          else ",".join(map(str, values)))


if __name__ == "__main__":
    import sys

    main(sys.argv[1:])
