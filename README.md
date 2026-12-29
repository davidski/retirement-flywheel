# RPMng

An open-source, locally hosted retirement cash-flow and tax projection model for
US retirees and pre-retirees: year-by-year balances, income, federal and state
taxes, required minimum distributions, Social Security timing and Roth conversion
what-ifs.

Status: engine complete; a local web app proof of concept (milestone 5). See [docs/SPEC.md](docs/SPEC.md).

## Run

```sh
uv run rpmng                  # http://127.0.0.1:8765, opens your browser
uv run rpmng --port 9000 --no-browser
uvx --from git+https://github.com/<owner>/RPMng rpmng
```

Scenarios are JSON files in `~/.rpmng/scenarios` (override with `RPMNG_SCENARIOS`). The server listens on
127.0.0.1 only. The one outside request is the typeface, from Bunny Fonts.

## Develop

```sh
just test     # pytest
just setup    # once: fetch the pinned Tailwind standalone CLI into .tools/
just css      # rebuild app/static/app.css (committed); add --watch while editing templates
```

RPMng is derived from RPM (Retiree Portfolio Model), used with the author's
permission, and reimplemented as open-source code.

Licensed under the [MIT License](LICENSE). Not financial or tax advice.
