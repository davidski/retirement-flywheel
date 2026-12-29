"""`flywheel`: serve the web app (127.0.0.1 by default) and open it in the browser."""

import argparse
import threading
import webbrowser

import uvicorn

from app.web import create_app


def main(argv=None):
    ap = argparse.ArgumentParser(prog="flywheel", description="Retirement Flywheel, a local retirement planning model: a tribute to RPM.")
    ap.add_argument("--host", default="127.0.0.1", help="address to bind (default 127.0.0.1; the app has no login, so keep it private)")
    ap.add_argument("--port", type=int, default=8765, help="port (default 8765)")
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    ap.add_argument(
        "--import", dest="book", nargs=2, metavar=("WORKBOOK", "NAME"), help="import an RPM v26/v27 workbook as scenario NAME, then exit"
    )
    args = ap.parse_args(argv)
    if args.book:
        return import_book(*args.book)
    url = f"http://{args.host}:{args.port}/"
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()  # ponytail: a fixed delay, not a wait for the socket
    print(f"Retirement Flywheel at {url} (Ctrl-C to stop)")
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")


def import_book(path, name):
    from app import rpm, store

    try:
        scenario, settings, flags = rpm.read(path)
        out = store.save(name, scenario, settings)
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(f"import failed: {e}") from None
    print(f"saved {out}")
    for f in flags:
        print(f"  not imported: {f}")
    return 0


if __name__ == "__main__":
    main()
