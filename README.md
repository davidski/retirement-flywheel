# Retirement Flywheel

> An open-source, tax-aware retirement projection engine for US retirees and
> pre-retirees, with a web interface that runs on your own machine.
> A tribute to [RPM](https://www.bogleheads.org/wiki/Retiree_Portfolio_Model).

Retirement Flywheel projects a household's finances year by year to show
whether Roth conversions pay off. Each plan is compared with a
baseline: the same plan with no Roth conversions. You see what a
conversion schedule gains or costs in present value. It is a projection, not
financial or tax advice.

![Results tab for a sample couple: portfolio balance of the plan against the no-conversion baseline, with Social Security and first-RMD markers, above the plan-minus-baseline chart](https://raw.githubusercontent.com/davidski/retirement-flywheel/main/docs/images/results.png)

*The Results tab, showing the built-in example couple.*

## Features

- **Roth conversion what-ifs** - Enter conversions year by year, or fill each
  year to a federal bracket, IRMAA tier, ACA limit, or AGI. Each target has a
  button that tries other targets for it against your draft and applies one
  with a click; a separate test tries each target alone against the baseline.
- **Tax-aware projections** - Federal and state income tax, NIIT, taxable
  Social Security, required minimum distributions (RMDs), IRMAA surcharges,
  the ACA premium tax credit, and the 10% early-withdrawal penalty on IRA
  draws before 59½, year by year, including a scheduled change in tax law
  such as a sunset.
- **Taxable-account cost basis** - Enter an opening basis and sales to cover
  spending realize long-term capital gains, which RPM does not model. See
  [cost basis](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md#45-taxable-account-cost-basis).
- **Every number shown** - A year table with CSV export, a Year detail tab
  that traces one year's cash flows and tax-return lines, and a Cash flow tab
  that shows where the money went.
- **Checked results** - Federal tax and the ACA credit are checked against
  PolicyEngine-US, and results against RPM v27. See
  [VALIDATION.md](https://github.com/davidski/retirement-flywheel/blob/main/docs/VALIDATION.md).
- **RPM workbook import** - Bring in an RPM v26 or v27 workbook's Setup
  inputs; anything it cannot map is flagged.

It also models two people, Social Security claiming and spousal benefits,
inherited IRAs, QCDs, an annuity, and cash events.

The full rules are in the [specification](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md).

## Getting started

### Requirements

Python 3.12 or later, plus one of these installers:

- [`pipx`](https://pipx.pypa.io/) (for example, `brew install pipx` or
  `python3 -m pip install --user pipx`).
- [`uv`](https://docs.astral.sh/uv/) (for example, `brew install uv`). `uv`
  also installs Python for you if needed.

### Install and run

Install the `flywheel` command with `pipx`, add its folder to your PATH, then
open a new terminal and run it:

```sh
pipx install retirement-flywheel
pipx ensurepath
# open a new terminal, then:
flywheel
```

Or with `uv`:

```sh
uv tool install retirement-flywheel
uv tool update-shell
# open a new terminal, then:
flywheel
```

The PATH step is safe to repeat; it changes nothing if the folder is already
on your PATH. Without it, `flywheel` may say `command not found` (or
`'flywheel' is not recognized…` on Windows). If `pipx` itself is not found,
use `python3 -m pipx` in its place (`python` or `py` on Windows).

To try the app once without installing it, run
`uvx --from retirement-flywheel flywheel`.

`flywheel` opens `http://127.0.0.1:8765` in your browser. To use another port
and open the browser yourself, run `flywheel --port 9000 --no-browser`. Press
Ctrl+C in the terminal to stop the server.

On first run the app creates an example couple to explore. Edit it, or create
your own scenario from the scenario list (click **All scenarios** in
the header), where you can also rename, duplicate, delete, or import an RPM
workbook. Results recalculate as you type; click **Save** to keep your changes.

![Setup tab for the example couple: the section index and the Who and when inputs, with the What you own section below](https://raw.githubusercontent.com/davidski/retirement-flywheel/main/docs/images/setup.png)

*The Setup tab for the same example.*

New to the app? [Getting started](https://github.com/davidski/retirement-flywheel/blob/main/docs/GETTING-STARTED.md) walks through the
example couple: which inputs matter most and what each result means.
The [parameter reference](https://github.com/davidski/retirement-flywheel/blob/main/docs/PARAMETERS.md) lists every scenario input the engine takes.

You can also [run the engine from the command line](#programmatic-use) or
[connect an AI agent](#use-with-an-ai-agent).

### Where your data lives

Scenarios are JSON files in `$XDG_DATA_HOME/flywheel/scenarios`, by default
`~/.local/share/flywheel/scenarios`. On Windows they're in
`%LOCALAPPDATA%\flywheel\scenarios`. To use another folder, set
`FLYWHEEL_SCENARIOS`.

The server listens on 127.0.0.1 only. Your scenarios never leave your
computer, and the app makes no outside requests: its typeface, Atkinson
Hyperlegible Next (SIL Open Font License), is bundled.

The app answers only to `127.0.0.1` and `localhost`. Behind a reverse proxy,
add its hostname with `FLYWHEEL_ALLOWED_HOSTS` (comma-separated, for example
`FLYWHEEL_ALLOWED_HOSTS=flywheel.example.com`). The app has no login, so put
authentication in front of it.

Flywheel is a single-user app. Everyone who reaches the server shares the same
scenarios, including unsaved changes. If you edit a scenario and don't save,
anyone else who opens it sees your edits, and their Save or Discard applies to
your edits too. The server keeps unsaved changes in memory only, so a restart or
redeploy loses them. Save your changes before you restart the server.

## Updating

Tax figures live in data files, one per tax year: [`flywheel/data/2026.toml`](https://github.com/davidski/retirement-flywheel/blob/main/flywheel/data/2026.toml),
[`flywheel/data/2027.toml`](https://github.com/davidski/retirement-flywheel/blob/main/flywheel/data/2027.toml) and so on. Each value cites its source, such
as an IRS revenue procedure. Updating to a new tax year is a data change, not a
code change.

To get new tax years, update your copy:

- With `pipx`, run `pipx upgrade retirement-flywheel`.
- With `uv tool`, run `uv tool upgrade retirement-flywheel`.
- With `uvx`, add `--refresh` to the command once to fetch the latest version.
- From a source checkout, run `git pull`.

If you installed from GitHub (a `git+https://` address), upgrading keeps
pulling from GitHub. To switch to the PyPI release, reinstall it once:

- With `pipx`, run `pipx install --force retirement-flywheel`.
- With `uv tool`, run `uv tool install --force retirement-flywheel`.
- With `uvx`, use `uvx --from retirement-flywheel flywheel` in place of the
  GitHub address.

Your scenarios are kept: they are stored outside the install.

Years after the last data file are projected by indexing. Federal brackets
and deductions grow with the **Inflation** rate you set in Setup; a rate of 0
freezes them. IRMAA tiers and state figures follow their own rules, and some
figures, such as Social Security and NIIT thresholds, are not indexed. See
[indexing after the last data year](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md#81-indexing-after-the-last-data-year)
for the full list.

To add a tax year yourself in a source checkout:

1. Copy the latest file to `flywheel/data/<year>.toml`, for example `flywheel/data/2028.toml`.
2. Set `year` in the copy to match the file name.
3. Update each value and its source citation from that year's publications.
4. Run `just test`.

A law change that adds a new kind of rule, rather than new amounts, needs a
code change.

## Parity mode

Retirement Flywheel is derived from RPM (Retiree Portfolio Model) v27. Where
RPM differs from tax law or first principles, Retirement Flywheel follows the
law by default. These differences are called quirks.

Parity mode reproduces RPM's modeling choices, so you can check a plan against
an existing RPM workbook. For planning, leave it off. It does not reproduce
RPM's confirmed calculation or law errors, so results can still differ. Those
are listed as documented divergences.

To turn it on, select **Reproduce RPM v27 quirks** in the **RPM compatibility**
section, the last on the Setup tab. The switch turns on every reproduced quirk
at once.

Review the [list of reproduced quirks](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md#13a-reproduced-behind-parity)
to decide whether you want each behavior. Differences that remain are listed
under [documented divergences](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md#13b-divergences) and
[RPM data differences](https://github.com/davidski/retirement-flywheel/blob/main/docs/SPEC.md#13c-known-rpm-v27-data-differences).

## Programmatic use

`flywheel run` runs the engine from the command line, without a server, and
prints the results as JSON, in the same versioned envelope as the web app's
results download (`format`, `schema`, then the scenario, settings, and
`results`):

```sh
flywheel run --example > my-plan.json   # a scenario file to edit
flywheel run my-plan.json               # year-by-year projection and warnings
flywheel run my-plan.json --compare     # plan against its no-conversion baseline
flywheel run my-plan.json --sweep       # one run per conversion fill target
```

A saved scenario's name works in place of a file path, and `-` reads the
scenario from stdin.

The projection engine is a Python package, `engine`, separate from the web
app. You can call it directly, for example from a notebook, without running a
server:

```python
from pathlib import Path

from flywheel.engine import compare, project
from flywheel.engine.serialize import loads

scenario, settings = loads(Path("my-plan.json").read_text())  # see "Where your data lives"

projection = project(scenario)  # .rows: one YearRow per year
comparison = compare(scenario, settings=settings)  # plan against its baseline
```

Each `YearRow` holds that year's account balances, earnings, withdrawals,
Roth conversion, and taxes. `engine.sweep` compares conversion schedules that
fill to different tax targets.

### Use with an AI agent

> [!CAUTION]
> An agent sends what it reads to its AI provider. That includes your
> scenario's balances, income, ages, and results. Check your provider's data
> policy before you give an agent your real figures, or use rounded or made-up
> numbers. The app itself never sends your data anywhere.

The [`flywheel` skill](https://github.com/davidski/retirement-flywheel/blob/main/skills/flywheel/SKILL.md) teaches an agent such as
Claude Code to write scenarios, run `flywheel run`, and read its results.

Install the skill globally with the [Skills CLI](https://skills.sh/docs/cli):

```sh
npx skills add davidski/retirement-flywheel --skill flywheel --global
```

With pnpm, use `pnpx` in place of `npx`.

After installing the skill, give your agent a scenario file or the name of a
saved scenario, then try a request like this:

> Run my "Example couple" plan against its baseline and tell me whether the
> conversions pay off in present value.

Update or remove it later with `npx skills update --global` or
`npx skills remove --global flywheel`.

## Develop

From a source checkout, run the app with `uv run flywheel`. Other tasks:

```sh
just test     # pytest
just lint     # ruff check and format check
just setup    # once: fetch the pinned Tailwind standalone CLI into .tools/
just css      # rebuild flywheel/app/static/app.css (committed); add --watch while editing templates
just validate-pe --n 300 --seed 2026  # compare federal tax with PolicyEngine-US on N seeded synthetic households
```

`just setup` downloads the Tailwind build for Apple silicon Macs. On Linux or
an Intel Mac, change the download name and SHA-256 in `.justfile` first.

Never commit spreadsheets or real household data. Tests and examples use
synthetic households only.

## About

### Acknowledgments

Retirement Flywheel wouldn't exist without RPM and its creator, BigFoot48.
Over many years they have built, refined, and freely shared RPM, and patiently
answered questions from everyone who used it. Their careful modeling of taxes,
RMDs, Social Security, and Roth conversions is the foundation this project
stands on. Thank you, BigFoot.

Thanks also to the [Bogleheads community](https://www.bogleheads.org/), whose
questions, bug reports, and discussion in the
[RPM forum thread](https://www.bogleheads.org/forum/viewtopic.php?t=97352)
helped shape the model.

### AI disclosure

AI was used to extract the logic from the RPM v27 spreadsheet and reimplement
it as code. I've worked with the agents to verify correctness, steer the
design, and keep the slop down. Always check financial tools from the
internet carefully, human-made or otherwise!

### Contact

Use issues for questions, bugs, and feature requests so others can benefit.
Email [code@deadheaven.com](mailto:code@deadheaven.com) about private or
sensitive matters. Never post your financial information to GitHub!

### License

Licensed under the [MIT License](https://github.com/davidski/retirement-flywheel/blob/main/LICENSE). Not financial or tax advice.
