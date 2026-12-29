"""`rpmng`: serve the web app on 127.0.0.1 only and open it in the browser."""

import argparse
import threading
import webbrowser

import uvicorn

from app.web import create_app


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rpmng", description="RPMng, a local retirement planning model.")
    ap.add_argument("--port", type=int, default=8765, help="port on 127.0.0.1 (default 8765)")
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = ap.parse_args(argv)
    url = f"http://127.0.0.1:{args.port}/"
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()  # ponytail: a fixed delay, not a wait for the socket
    print(f"RPMng at {url} (Ctrl-C to stop)")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
