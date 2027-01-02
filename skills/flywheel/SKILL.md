---
name: flywheel
description: "Run the Retirement Flywheel engine on a scenario and read its results correctly: year-by-year projections, the plan-against-baseline comparison, and the Roth conversion sweep. Use when asked to project a retirement plan, test a Roth conversion schedule, compare a plan with its no-conversion baseline, find the best conversion fill target, or explain a Flywheel number (taxes, RMDs, IRMAA, heirs' tax, present value)."
---

# Retirement Flywheel

Retirement Flywheel is a tax-aware retirement projection engine. This skill runs it
headlessly with `flywheel run` and explains what comes back. It is a projection,
not financial or tax advice: say so when you present results.

## Run it

`flywheel` is installed with `pipx` or `uv tool` (see the project README). From a
source checkout, use `uv run flywheel`.

```sh
flywheel run --example > plan.json      # a complete scenario file to copy and edit
flywheel run plan.json                  # the projection, in .results: {rows, warnings}
flywheel run plan.json --compare        # plan against its no-conversion baseline
flywheel run plan.json --sweep          # one run per conversion fill target
flywheel run "Example couple" --compare # a scenario saved in the web app, by name
cat plan.json | flywheel run -          # a scenario from stdin
```

Output is JSON on stdout: an envelope with `format` (`"flywheel-results"`),
`schema` (check it is `1`), `app_version`, `tax_data_years`, `scenario`,
`settings`, and `results`, which holds the run. An invalid scenario exits with status 1 and a
`run failed: <reason>` message on stderr. Output is large (one row per year,
every account): pipe it through `jq` or a short Python script and pull only
the fields you need, for example
`flywheel run plan.json --compare | jq '.results | {diff, heirs_benefit, years_above}'`.

## Write a scenario

Start from `flywheel run --example` and change values. A field left out takes
its default from `docs/PARAMETERS.md`; fields without a default must be present.
The rules:

- Numbers that are money or rates are **strings** (`"90000"`, `"0.05"`). Rates
  are fractions: 5% is `"0.05"`. Years and ages are plain integers.
- Account names (`"IRA 1"`, `"Roth 1"`, `"taxable"`) are referenced elsewhere,
  such as in `conversions.source` and `conversions.target`. Rename them everywhere
  or not at all.
- `conversions` holds the Roth conversion plan: `entered` lists `[year, amount]`
  pairs; `schedule` is a first amount with a yearly change over an age range;
  `fills` (up to three limits; the smallest amount each year) convert up to a target each year (`bracket`, `irmaa`, `aca`, `agi`).
  `null` means no conversions.
- `round_to` (default `"100"`) rounds every computed amount. Use `"0.01"` for
  exact cents when you plan close to an IRMAA or ACA cliff.
- Leave `parity` set to `false`. It reproduces another tool's quirks and is not
  meant for planning.
- `settings` holds the output settings: `discount_rate` (real, for present value)
  and the heirs' tax rate, pattern, and age.

The specification, `docs/SPEC.md` in the project repository, defines every input.

## Read the results

All money is a decimal string in nominal dollars unless the field ends in `_pv`.

The fields below are inside `results`.

**Projection** (`flywheel run plan.json`): `rows` holds one entry per year.

- `start`, `earnings`, and `end` are per account, keyed by account name plus `"taxable"`.
- `rmd`, `conversion`, `qcd`, `scheduled`, `automatic`: withdrawals for the year,
  totaled across accounts. `automatic` is what the engine withdrew to keep the
  taxable account at its minimum.
- `tax`: that year's return. `agi`, `taxable_income`, `ordinary_tax`, `niit`,
  `total` (federal), and `state.tax`.
- `household`: filing status (`mfj`), ages, who is alive, Social Security, and pensions.
- `medicare`: IRMAA tier and surcharge. `aca`: the premium tax credit.
- `warnings`: strings in the form `"<year>: <message>"`. Always report them. A
  negative balance or a capped conversion means the plan as written can't happen.

**Comparison** (`--compare`): the baseline is the same plan with no Roth
conversions (SPEC 9.1).

- `diff` = plan minus baseline. Positive `ending_pv` is good for the plan. For
  taxes, a negative number means the plan pays less.
- `heirs_benefit` = baseline heirs' tax minus plan heirs' tax. A positive number
  means heirs owe less under the plan.
- `years_above` and `years_below`: the years in which the plan's portfolio ends
  above or below the baseline's.
- `plan_summary` and `baseline_summary` hold the lifetime totals for each case.
- `narrowed`: the two cases cover different years, so the comparison covers
  only the years they share.

Things that mislead if you skip them:

- Judge a plan by its present-value figures (`ending_pv`, `taxes_pv`,
  `after_tax_income_pv`), not its nominal totals. Present value discounts by
  inflation and the real `discount_rate` together.
- Nominal and present-value figures can move in opposite directions: for
  example, more lifetime tax but a higher `ending_pv`. Report both instead of
  calling one of them the result.
- `after_tax_income` counts IRA and Roth growth and leaves out withdrawals. It
  is not spendable income.
- IRMAA surcharges are reported next to taxes and are not included in them.
  The sweep's `taxes` measure is the exception: it includes them.

**Sweep** (`--sweep`): `baseline` is the baseline's outcome. `rows` has one entry
per `target`, where `[kind, level]` is one of:

- `[null, "0"]`: no conversions.
- `["bracket", "0.22"]`: fill to the top of the 22% bracket.
- `["irmaa", "2"]`: fill to IRMAA tier 2.

Each row has `plan` (outcome) and `diff` (row minus baseline), measured in present value:

- `ending`: higher is better.
- `taxes`: federal, state, and IRMAA. Lower is better.
- `after_tax`: higher is better.
- `heirs_tax`: lower is better.
- `net`: `ending` minus `heirs_tax`. Higher is better.
- `irmaa_years` and `aca_years`: lower is better.

`warnings` counts the years in which a fill hit its cap. The best row depends on
the measure: name the measure you rank by, and show the runner-up when it's close.

## When results look wrong

Check the inputs before you doubt the engine: rates given as percentages
instead of fractions, a `death_age` that shortens the plan, or `auto_withdrawals`
pulling from an unexpected account. To explain a year, read that row's `tax` and
`flows`. For each account, `end` = `start` + `flows` + `earnings`.
