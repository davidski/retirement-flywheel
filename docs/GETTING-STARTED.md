# Getting started: a walkthrough of the example couple

This guide walks through the example scenario that ships with Retirement
Flywheel. It shows which inputs change the answer most and what each result
means. Read it with the app open. To install and start the app, see
[Install and run](../README.md#install-and-run).

Retirement Flywheel is a projection, not financial or tax advice. The figures
below are rounded and come from the app as of this guide's last update. If
your version shows slightly different numbers, that's expected after a tax
data update.

## 1. Open the example

On first run, the app creates a scenario named **Example couple**. If you
deleted it, open **New scenario** in the scenario list and pick **The example
household's inputs**.

The example household:

- Two people, born in 1962 and 1964, both planned to age 95. The plan runs 30
  years, 2027 to 2056.
- $1.6 million and $800,000 in traditional IRAs, $250,000 in Roth IRAs, and
  $600,000 in a taxable account.
- $90,000 a year of living expenses, growing with 2.5% inflation.
- Social Security claimed at 70 by both.
- A flat 4% state income tax.
- Roth conversions of $100,000 a year from the first person's IRA, 2027 to
  2036.

Large IRAs plus delayed Social Security leave low-income years in the early
60s and large required minimum distributions (RMDs) later. That is a common
case for Roth conversions, so the result is easy to read.

## 2. Plan and baseline

Every result compares two projections:

- **Plan**: the scenario as entered, with its Roth conversions.
- **Baseline**: the same scenario with no conversions.

Everything else is shared: returns, spending, Social Security, and taxes. Any
difference between the two comes from the conversions. See
[Baseline](SPEC.md#91-baseline).

## 3. Read the Results tab

Open **Results**. Read it from the top down.

### The headline

The headline at the top of **Results** has this form, with your figures in
place of the ellipses:

> With these conversions you end $… better off after all taxes. Conversions pay off
> from …, at ages … / ….

The amount is the strip's Value of conversions, in present value.
The second part is the break-even age: "and ahead from the first year" when
the plan never falls behind, or "Conversions don't pay off before the plan ends".
If the plan also uses the alternate Social Security set or baseline-only IRA
withdrawal adjustments, the headline compares the plan with the baseline instead
of crediting the conversions, and names what differs.

For the example, you end about **$168,000 better off**, ahead from the first
year.

**Present value** turns a future amount into today's dollars. Each year's
amount is divided by inflation (2.5%) and by a further real discount rate
(3% by default). A dollar in 2056 counts for much less than a dollar today.
See [Present value](SPEC.md#92-per-year-and-summary-outputs).

### The summary strip

The strip stays at the top of every tab. Each figure is plan minus baseline:

| Figure               | Meaning                                                                                                                                             | Example         |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| Value of conversions | Portfolio at the end of the plan, minus the tax your heirs would pay on it, in present value.                                                       | About +$170,000 |
| Break-even age       | Your age (and your partner's) in the year the plan pulls ahead of the baseline and stays ahead, as if the plan ended each year. Links to that year. | 65 / 63 (2027)  |
| Lifetime income tax  | Federal and state tax over all years, in present value. Negative means the plan pays less.                                                          | About −$50,000  |
| Heirs' tax avoided   | Tax your heirs would not pay on the IRAs they inherit, in present value.                                                                            | About +$40,000  |

A figure shown in red works against the plan.

The conversions pay tax early, in years when the household's tax rate is
low. In return, they leave
smaller IRAs, so later RMDs and the heirs' tax are smaller. In the example,
the plan's portfolio is behind the baseline for 20 years and ahead only in
the last 10, but it ends ahead. Take off the heirs' tax each year and it is
ahead from the first year, which the break-even age shows. A plan that wins late is worth less if you
die early (see section 4).

**Heirs' tax** assumes your heirs withdraw the remaining traditional IRAs
over 10 years and pay a flat 20% by default. Roth and taxable accounts pass
without that tax. Subtract the heirs' tax from the ending portfolio and you
get the portfolio **net of heirs' tax**, the measure section 4 uses. See [Heirs' tax benefit](SPEC.md#93-heirs-tax-benefit).

### The charts and the year table

The first chart shows the plan's portfolio against the baseline's, with
markers for Social Security and the first RMD. Its lower panel shows the
balances, plan minus baseline, each year. It counts no tax still owed on the
IRAs, so the example's plan looks behind for 20 years there. **Value of
conversions**, next in the list, takes that tax off each year. Both show
inflation-adjusted dollars without the extra discount, so their last points
are larger than the strip's figures.

Below the charts, **Year by year** shows the plan a year to a row, in tabs of
columns. Hover over the table to copy it or save it as CSV, with the columns
shown. For every column, or the whole run as JSON, use **Download the results**
under the assumptions, or at the bottom of the tab.

## 4. Which inputs matter most

The table below changes one input at a time on the example. Each row shows
the plan's advantage over the baseline, net of heirs' tax, in present value.
With the example's inputs unchanged, the advantage is about $170,000. The
example's value is in parentheses.

| Input changed                             | Plan's advantage        | Effect |
| ----------------------------------------- | ----------------------- | ------ |
| Real discount rate 0% (3% in the example) | About $410,000          | Large  |
| Returns 7% on every account (4–5%)        | About $270,000          | Large  |
| Real discount rate 5%                     | About $95,000           | Large  |
| Inflation 4% (2.5%)                       | About $95,000           | Large  |
| Returns 3% on every account               | About $55,000           | Large  |
| Heirs' tax rate 0% (20%)                  | About $130,000          | Medium |
| Heirs' tax rate 32%                       | About $190,000          | Medium |
| Both die at 85 (95)                       | About $110,000          | Medium |
| Living expenses $130,000 ($90,000)        | About $115,000          | Medium |
| Social Security at 67 (70)                | About $150,000          | Small  |
| IRAs halved                               | About $150,000          | Small  |
| State tax 0% or 9% (4%)                   | About $160,000–$165,000 | Small  |

What this shows:

- **In this example, conversions came out ahead in every variation above.**
  That follows from this household's assumptions and the twelve one-at-a-time
  changes tested, not a general rule. For your own plan, compare it with its
  baseline; conversions can cost more than they save.
- **Returns matter most among real-world inputs.** Higher returns grow the
  IRAs, so the RMDs and heirs' tax that conversions avoid also grow.
- **The discount rate and inflation change the measurement, not the
  outcome.** They set how much future dollars count today. Pick a rate you
  believe and keep it fixed when comparing plans.
- **Heirs' tax rate and life expectancy** change how much of the benefit
  arrives after you die. If leaving money to heirs doesn't matter to you,
  set the heirs' tax rate to 0%.
- **Social Security age, state tax, and IRA size** move the advantage little
  here. They matter more for choosing *how much* to convert. With half the
  IRA, the best conversion target falls from the 22% bracket to the 12%
  bracket.

## 5. Find the best conversion amount

The example converts a fixed $100,000 a year. On the **Roth conversions** tab,
open **Test one target by itself** under step 2 to see the alternatives.
**Test targets** reruns the plan once for each target, such as "fill the 12%
bracket each year", and compares each run with the baseline.

For the example, filling the **22% bracket** scores highest on **Value of
conversions**: about $225,000 against the baseline, compared with about $170,000
for the fixed $100,000. To use a target, add it in step 2 (set step 1 to
**None** first to replace the fixed amounts). When the plan has no conversions,
each row also has an **Add** button. Select **Save** to keep it.

The test ranks one measure at a time. A target that wins on ending
portfolio can lose on years with a Medicare surcharge (IRMAA). Choose the
measure that matches your goal. See
[Conversion sweep](SPEC.md#95-conversion-sweep).

Once your plan has a target in step 2, select **Compare other targets for
target 1** (or **Compare targets for the whole plan** with no target) to try
other targets in its place. Your step 1 amounts and any other targets stay as
they are. Each row shows the change from your draft in value, tax, and heirs'
tax. **Use** swaps in that target, and **Remove** on the **Without target 1** row removes
it. Nothing is saved until you select **Save**. See
[Comparing other targets for one target](SPEC.md#951-comparing-other-targets-for-one-target).

Amounts are rounded to $100 by default. If you plan just under an ACA or
IRMAA cliff, leave a margin or pick a smaller **Round to**. See
[rounding](SPEC.md#32-rounding).

## 6. Check one year in detail

Open **Year detail** and pick a conversion year, such as 2027, from the
**Year** list. The tab traces the year's cash flows, account changes, and
tax-return lines for plan and baseline. Use it to check where a figure comes from: the conversion amount,
the tax it adds, and the account the tax was paid from.

## 7. Make it yours

1. In the scenario list, open the **⋯** menu next to **Example couple**,
   choose **Duplicate**, and give the copy a name.
2. In **Setup**, enter your birth years (and birth months, which place a Social
   Security claim and date the early-withdrawal penalty's 59½), balances,
   spending, Social Security benefits, and state tax.
3. In **Roth conversions**, set step 1 (none, a calculated
   schedule, or amounts you enter), then optionally a step 2 target to convert more up to. **Add another target** adds a second
   and a third, each with its own ages; where ages overlap, the smallest conversion any target allows is made.
   The grid's **Set by** column then says, for each year, whether the amount is the
   minimum you entered, a target, or all the IRA holds.
4. Click **Save** to keep your changes. Results recalculate as you type, but
   nothing is stored until you save.
5. Test the targets, then check a few years in **Year detail**.

If you use RPM, you can import the Setup inputs of an RPM v26 or v27
workbook from the scenario list instead. See
[RPM workbook import](SPEC.md#112-rpm-workbook-import).

## What this guide doesn't cover

- The model's limits and the independent checks of its tax math: see
  [VALIDATION.md](VALIDATION.md).
- Every input and rule: see [SPEC.md](SPEC.md).
- ACA premium credits before Medicare: the example doesn't use them. Turn on
  the ACA inputs in **Setup** if you retire before 65 and buy insurance on the
  marketplace.
