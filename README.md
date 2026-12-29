# Retirement Flywheel

> An open-source, locally hosted retirement cash-flow and tax projection model
> for US retirees and pre-retirees. A tribute to [RPM](https://www.bogleheads.org/wiki/Retiree_Portfolio_Model).

Retirement Flywheel projects a household's finances year by year: balances,
income, federal and state taxes, required minimum distributions (RMDs), Social
Security timing, and Roth conversion what-ifs. Each plan is compared with a
baseline, the same plan without conversions, so you can see what a conversion
schedule gains or costs in present value.

![Results tab for a sample couple: portfolio balance of the plan against the no-conversion baseline, with Social Security and first-RMD markers, above the year-by-year table](docs/images/results.png)

*The Results tab, showing the built-in example couple.*

## Features

- **Taxes** - Federal ordinary and capital-gains brackets, the 65+ and senior
  deductions, NIIT, taxation of Social Security, and a flat state rate.
- **Accounts** - Taxable, traditional IRA, and Roth accounts for one or two
  people, with asset-class returns, rebalancing, and an allocation change age.
- **Income** - Social Security with claiming-age choices and spousal benefits,
  pensions, other income, earned income, and a single-premium immediate annuity.
- **Withdrawals** - RMDs, up to two inherited IRAs (10-year rule or stretch),
  QCDs, and scheduled and automatic withdrawals.
- **Roth conversions** - Entered year by year or calculated from a first
  amount, yearly change, and age range.
- **Medicare** - IRMAA surcharges, with the two-year income lookback.
- **Comparison** - Present-value summary against the baseline, the heirs' tax
  benefit, a comparison with another scenario, and CSV export of the year table.

The full rules are in the [specification](docs/SPEC.md).

## Getting started

### Requirements

- [`uv`](https://docs.astral.sh/uv/) (for example, `brew install uv`).

### Run the app

Run the app from a source checkout:

```sh
uv run flywheel                  # http://127.0.0.1:8765, opens your browser
uv run flywheel --port 9000 --no-browser
```

Or run it without a checkout:

```sh
uvx --from git+https://github.com/davidski/retirement-flywheel flywheel
```

On first run the app creates an example couple to explore. Edit it, or create
your own scenario from **All scenarios**. Results recalculate as you type;
click **Save** to keep your changes.

![Setup tab for the example couple: plan, household, spending, Medicare, inherited IRA, and Roth conversion inputs](docs/images/setup.png)

*The Setup tab for the same example.*

### Where your data lives

Scenarios are JSON files in `$XDG_DATA_HOME/flywheel/scenarios`, by default
`~/.local/share/flywheel/scenarios`. To use another folder, set
`FLYWHEEL_SCENARIOS`.

The server listens on 127.0.0.1 only. Your scenarios never leave your
computer. The only outside request is for the typeface, from Bunny Fonts.

## Updating

Tax figures live in data files, one per tax year: [`data/2026.toml`](data/2026.toml),
[`data/2027.toml`](data/2027.toml) and so on. Each value cites its source, such
as an IRS revenue procedure. Updating to a new tax year is a data change, not a
code change.

To get new tax years, update your copy:

- From a source checkout, run `git pull`.
- With `uvx`, add `--refresh` to the command once to fetch the latest version.

Years after the last data file are projected by indexing. You set the
federal indexing rate; a rate of 0 freezes every indexed figure. Some figures,
such as Social Security and NIIT thresholds, are not indexed. See
[indexing after the last data year](docs/SPEC.md#81-indexing-after-the-last-data-year)
for the full list.

To add a tax year yourself, copy the latest file to `data/<year>.toml`, update
each value from the cited source, and run `just test`. A law change that adds
a new kind of rule, rather than new amounts, needs a code change.

## Parity mode

Retirement Flywheel is derived from RPM (Retiree Portfolio Model) v27. Where
RPM differs from tax law or first principles, Retirement Flywheel follows the
law by default. These differences are called quirks.

Parity mode reproduces RPM's quirks as faithfully as possible, so your results
match RPM's. It's useful for checking a plan against an existing RPM workbook.
For planning, leave it off.

To turn it on, select **Reproduce RPM quirk** in the Plan section of the Setup
tab.

Review the [list of reproduced quirks](docs/SPEC.md#14a-reproduced-behind-parity)
to decide whether you want each behavior. Differences that Retirement Flywheel
fixes without a switch are listed under
[documented divergences](docs/SPEC.md#14b-documented-divergences).

## Develop

```sh
just test     # pytest
just lint     # ruff check and format check
just setup    # once: fetch the pinned Tailwind standalone CLI into .tools/
just css      # rebuild app/static/app.css (committed); add --watch while editing templates
```

Never commit spreadsheets or real household data. Tests and examples use
synthetic households only.

### AI disclosure

AI was used to extract the logic from the RPM v27 spreadsheet and reimplement
it as code. I've worked with the agents to verify correctness, steer the
design, and keep the slop down. Always review financial guidance from the internet carefully, human or otherwise!

### Contact

Use issues for questions, bugs, and feature requests so others can benefit.
Email [code@deadheaven.com](mailto:code@deadheaven.com) about private or sensitive matters. Never post your
financial information to GitHub!

### License

Licensed under the [MIT License](LICENSE). Not financial or tax advice.
