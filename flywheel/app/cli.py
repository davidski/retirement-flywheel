"""`flywheel`: serve the web app (127.0.0.1 by default) and open it in the browser."""

import argparse
import json
import sys
import threading
import webbrowser

import uvicorn

from flywheel.app.web import create_app


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["run"]:
        return run(argv[1:])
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
    from flywheel.app import rpm, store

    try:
        scenario, settings, flags = rpm.read(path)
        out = store.save(name, scenario, settings)
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(f"import failed: {e}") from None
    print(f"saved {out}")
    for category, group in rpm.grouped(flags):
        print(f"{category} ({len(group)}):")
        for f in group:
            print(f"  {f}")
    return 0


def run(argv):
    """`flywheel run`: project a scenario headlessly and print the result as JSON (for scripts and agents)."""
    ap = argparse.ArgumentParser(prog="flywheel run", description="Run the engine on a scenario and print JSON to stdout.")
    ap.add_argument("scenario", nargs="?", help="scenario file path, saved scenario name, or - for stdin")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--compare", action="store_true", help="plan against its no-conversion baseline (default: the projection)")
    mode.add_argument("--sweep", action="store_true", help="one run per conversion fill target, each against the baseline")
    mode.add_argument("--example", action="store_true", help="print the built-in example couple's scenario file, a template to edit")
    args = ap.parse_args(argv)
    from flywheel.engine import compare, project
    from flywheel.engine.serialize import dumps, loads, results_doc
    from flywheel.engine.sweep import sweep

    if args.example:
        from flywheel.app import form

        b = form.build(form.EXAMPLE)
        print(dumps(b.scenario, b.settings), end="")
        return 0
    if not args.scenario:
        ap.error("give a scenario, or --example")
    try:
        report = []
        if args.scenario == "-":
            scenario, settings = loads(sys.stdin.read(), report)
        elif args.scenario.endswith(".json"):
            with open(args.scenario, encoding="utf-8") as f:
                scenario, settings = loads(f.read(), report)
        else:
            from flywheel.app import store

            scenario, settings = store.load(args.scenario, report=report)
        for line in report:
            print(line, file=sys.stderr)
        if args.sweep:
            out = sweep(scenario, settings)
        elif args.compare:
            out = compare(scenario, settings=settings)
        else:
            out = project(scenario)
    except (ValueError, OSError) as e:
        raise SystemExit(f"run failed: {e}") from None
    from flywheel.app.web import app_version

    json.dump(results_doc(out, scenario, settings, app_version()), sys.stdout, indent=1)
    print()
    return 0


if __name__ == "__main__":
    main()
