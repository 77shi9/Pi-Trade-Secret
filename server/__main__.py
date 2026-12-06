"""Launch the s3scope API server:  python -m server [--db PATH] [--site URL]"""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from server.app import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description="s3scope API server")
    parser.add_argument("--db", default=str(Path(__file__).resolve().parents[1]
                                           / "data" / "governance.sqlite3"))
    parser.add_argument("--site", default=None, help="默认站点 URL（可选）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    app = create_app(args.db, args.site)
    print(f"s3scope API: http://{args.host}:{args.port}/docs")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
