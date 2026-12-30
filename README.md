# Retirement Flywheel

> An open-source, tax-aware retirement projection engine for US retirees and
> pre-retirees, with a web interface that runs on your own machine.
> A tribute to [RPM](https://www.bogleheads.org/wiki/Retiree_Portfolio_Model).

Retirement Flywheel projects a household's finances year by year: balances,
income, federal and state taxes, required minimum distributions (RMDs), Social
Security timing, and Roth conversion what-ifs. Each plan is compared with a
baseline: the same plan with no Roth conversions. The baseline uses the
plan's Social Security unless you give it its own settings. You see what a
conversion schedule gains or costs in present value. It is a projection, not
financial or tax advice. Amounts are rounded to $100 by default; when you
plan just under an ACA or IRMAA cliff, leave a margin or pick a smaller
**Round to** (see [rounding](docs/SPEC.md#32-rounding)).

![Results tab for a sample couple: portfolio balance of the plan against the no-conversion baseline, with Social Security and first-RMD markers, above the plan-minus-baseline chart](docs/images/results.png)

*The Results tab, showing the built-in example couple.*

## Features

- **Roth conversion sweep** - The Sweep tab runs the plan once per fill
  target (the top of each federal bracket, each IRMAA tier, or an ACA income
  limit) and compares each run with the baseline in present value. Apply the
  best target to the plan with one click. See
  [conversion sweep](docs/SPEC.md#95-conversion-sweep).
- **Roth conversions** - Entered year by year, calculated from a first
  amount, yearly change, and age range, or filled each year to a bracket,
  IRMAA tier, ACA limit, or AGI.
- **Health-care costs** - The ACA premium tax credit before Medicare, and
  IRMAA surcharges with the two-year income lookback.
- **Checked results** - Federal tax and the ACA credit are checked against
  PolicyEngine-US, an independent tax model, and results are checked against
  RPM v27. [VALIDATION.md](docs/VALIDATION.md) lists what is checked and what
  is not.
- **Every number shown** - A year table with CSV export, and a Year detail
  tab that traces one year's cash flows, account changes, and tax-return
  lines.
- **RPM workbook import** - Read the Setup inputs of an RPM v26 or v27
  workbook into a scenario. Inputs it cannot map are flagged. See
  [RPM workbook import](docs/SPEC.md#112-rpm-workbook-import).
- **Taxes** - Federal brackets for ordinary income and long-term capital
  gains, the additional standard deduction for people 65 and older, the
  temporary senior deduction, net investment income tax (NIIT), tax on Social
  Security benefits, and flat-rate or bracketed state tax.
- **Taxable-account cost basis** - With an opening basis entered, sales
  realize capital gains. Basis is one average cost for the whole account;
  capital losses and carryforwards are not modeled, and parity mode ignores
  basis. See [cost basis](docs/SPEC.md#45-taxable-account-cost-basis).
- **Accounts** - Taxable, traditional IRA, and Roth accounts for one or two
  people, with asset-class returns, rebalancing, and an allocation change age.
- **Income** - Social Security with claiming-age choices and spousal benefits,
  pensions, other income, earned income, a single-premium immediate annuity
  (SPIA), and one-time cash events such as an inheritance or a large purchase.
- **Withdrawals** - RMDs, up to two inherited IRAs (10-year rule or stretch),
  scheduled withdrawals, qualified charitable distributions (QCDs), and
  automatic withdrawals to keep the taxable account at its minimum.
- **Comparison** - Present-value summary against the baseline, an estimate of
  the heirs' tax saved in the year after the plan ends, and a comparison with
  another scenario covering the same years.

The full rules are in the [specification](docs/SPEC.md).

## Getting started

### Requirements

Python 3.12 or later, plus one of these installers:

- [`pipx`](https://pipx.pypa.io/) (for example, `brew install pipx` or
  `python3 -m pip install --user pipx`).
- [`uv`](https://docs.astral.sh/uv/) (for example, `brew install uv`). `uv`
  also installs Python for you if needed.

### Install and run

Install the `flywheel` command with `pipx`:

```sh
pipx install "retirement-flywheel @ git+https://github.com/davidski/retirement-flywheel"
flywheel
```

Or with `uv`:

```sh
uv tool install "retirement-flywheel @ git+https://github.com/davidski/retirement-flywheel"
flywheel
```

To try the app once without installing it, run
`uvx --from "retirement-flywheel @ git+https://github.com/davidski/retirement-flywheel" flywheel`.

`flywheel` opens `http://127.0.0.1:8765` in your browser. To use another port
and open the browser yourself, run `flywheel --port 9000 --no-browser`. Press
Ctrl+C in the terminal to stop the server.

On first run the app creates an example couple to explore. Edit it, or create
your own scenario from the scenario list (**All scenarios** in the header, or
the **Retirement Flywheel** title), where you can also rename, duplicate,
delete, or import an RPM workbook. Results recalculate as you type; click
**Save** to keep your changes.

![Setup tab for the example couple: plan, household, taxes, spending, and account inputs](docs/images/setup.png)

*The Setup tab for the same example.*

New to the app? [Getting started](docs/GETTING-STARTED.md) walks through the
example couple: which inputs matter most and what each result means.

You can also [run the engine from the command line](#programmatic-use) or
[connect an AI agent](#use-with-an-ai-agent).

### Where your data lives

Scenarios are JSON files in `$XDG_DATA_HOME/flywheel/scenarios`, by default
`~/.local/share/flywheel/scenarios`. To use another folder, set
`FLYWHEEL_SCENARIOS`.

The server listens on 127.0.0.1 only. Your scenarios never leave your
computer, and the app makes no outside requests: its typeface, Atkinson
Hyperlegible Next (SIL Open Font License), is bundled.

The app answers only to `127.0.0.1` and `localhost`. Behind a reverse proxy,
add its hostname with `FLYWHEEL_ALLOWED_HOSTS` (comma-separated, for example
`FLYWHEEL_ALLOWED_HOSTS=flywheel.example.com`). The app has no login, so put
authentication in front of it.

## Updating

Tax figures live in data files, one per tax year: [`data/2026.toml`](data/2026.toml),
[`data/2027.toml`](data/2027.toml) and so on. Each value cites its source, such
as an IRS revenue procedure. Updating to a new tax year is a data change, not a
code change.

To get new tax years, update your copy:

- With `pipx`, run `pipx upgrade retirement-flywheel`.
- With `uv tool`, run `uv tool upgrade retirement-flywheel`.
- With `uvx`, add `--refresh` to the command once to fetch the latest version.
- From a source checkout, run `git pull`.

Years after the last data file are projected by indexing. Federal brackets
and deductions grow with the **Inflation** rate you set in Setup; a rate of 0
freezes them. IRMAA tiers and state figures follow their own rules, and some
figures, such as Social Security and NIIT thresholds, are not indexed. See
[indexing after the last data year](docs/SPEC.md#81-indexing-after-the-last-data-year)
for the full list.

To add a tax year yourself in a source checkout:

1. Copy the latest file to `data/<year>.toml`, for example `data/2028.toml`.
2. Set `year` in the copy to match the file name.
3. Update each value and its source citation from that year's publications.
4. Run `just test`.

A law change that adds a new kind of rule, rather than new amounts, needs a
code change.

## Parity mode

Retirement Flywheel is derived from RPM (Retiree Portfolio Model) v27. Where
RPM differs from tax law or first principles, Retirement Flywheel follows the
law by default. These differences are called quirks.

Parity mode reproduces RPM's quirks as faithfully as possible, so you can
check a plan against an existing RPM workbook. For planning, leave it off.
Results can still differ, because some differences have no switch.

To turn it on, select **Reproduce RPM v27 quirks** in the **RPM compatibility**
section, the last on the Setup tab. The switch turns on every reproduced quirk
at once.

Review the [list of reproduced quirks](docs/SPEC.md#13a-reproduced-behind-parity)
to decide whether you want each behavior. Differences that remain are listed
under [documented divergences](docs/SPEC.md#13b-documented-divergences) and
[RPM data differences](docs/SPEC.md#13c-known-rpm-v27-data-differences).

## Programmatic use

`flywheel run` runs the engine from the command line, without a server, and
prints the results as JSON:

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

from engine import compare, project
from engine.serialize import loads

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

The [`flywheel` skill](skills/flywheel/SKILL.md) teaches an agent such as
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
just css      # rebuild app/static/app.css (committed); add --watch while editing templates
just validate-pe 300 2026  # compare federal tax with PolicyEngine-US on N seeded synthetic households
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

Licensed under the [MIT License](LICENSE). Not financial or tax advice.
