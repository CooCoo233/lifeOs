"""Start the production ASGI service on one worker with direct TLS."""

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

import uvicorn


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cert", type=Path, required=True, help="PEM certificate chain")
    parser.add_argument("--key", type=Path, required=True, help="PEM private key")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8443)
    args = parser.parse_args(argv)
    if os.environ.get("LIFEOS_ENV") != "production":
        parser.error("正式部署必须显式设置 LIFEOS_ENV=production。")
    if not args.cert.is_file() or not args.key.is_file() or not 1 <= args.port <= 65535:
        parser.error("必须提供可读取的 TLS 证书、私钥及有效端口。")

    # Validate the settings before asking Uvicorn to open a listener.
    from app.core import config

    if not config.AUTH_COOKIE_SECURE:
        parser.error("生产 Cookie 配置未生效。")
    uvicorn.run("app.main:app", host=args.host, port=args.port, workers=1, proxy_headers=False,
                ssl_certfile=str(args.cert), ssl_keyfile=str(args.key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
