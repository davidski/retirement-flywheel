# Retirement Flywheel

A tribute to RPM.

An open-source, locally hosted retirement cash-flow and tax projection model for
US retirees and pre-retirees: year-by-year balances, income, federal and state
taxes, required minimum distributions, Social Security timing and Roth conversion
what-ifs.

Status: engine complete; a local web app proof of concept (milestone 5). See [docs/SPEC.md](docs/SPEC.md).

## Run

```sh
uv run flywheel                  # http://127.0.0.1:8765, opens your browser
uv run flywheel --port 9000 --no-browser
uvx --from git+https://github.com/<owner>/retirement-flywheel flywheel
```

Scenarios are JSON files in `$XDG_DATA_HOME/flywheel/scenarios`, by default `~/.local/share/flywheel/scenarios` (override with `FLYWHEEL_SCENARIOS`; an existing `~/.rpmng/scenarios` is still used until the new folder exists). The server listens on
127.0.0.1 only. The one outside request is the typeface, from Bunny Fonts.

## Develop

```sh
just test     # pytest
just setup    # once: fetch the pinned Tailwind standalone CLI into .tools/
just css      # rebuild app/static/app.css (committed); add --watch while editing templates
```

Retirement Flywheel is derived from RPM (Retiree Portfolio Model), used with the author's
permission, and reimplemented as open-source code.

Licensed under the [MIT License](LICENSE). Not financial or tax advice.
