# Changelog

## [0.4.0](https://github.com/davidski/retirement-flywheel/compare/v0.3.0...v0.4.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* imports change from engine/app to flywheel.engine/flywheel.app.

### Features

* add an include switch for each inherited IRA ([2a345b6](https://github.com/davidski/retirement-flywheel/commit/2a345b640846d53fe11e9eaa57aa895b6ec9cd4f))
* add include switches for QCD streams and cash events ([725628c](https://github.com/davidski/retirement-flywheel/commit/725628c08ca51035bc2b00dc91c22d7ae69722fb))
* **app:** flag cash shortfalls and running out of money in the summary strip ([e0224e7](https://github.com/davidski/retirement-flywheel/commit/e0224e7056b075a48eee9cc9850f8ae08e57ba2b))
* **app:** flag cash shortfalls in the summary strip ([89dfd43](https://github.com/davidski/retirement-flywheel/commit/89dfd431bb2fa37b0d44594a84665fe4a7aebbab))
* **app:** merge the plan and baseline cash lines when they match ([af9eb41](https://github.com/davidski/retirement-flywheel/commit/af9eb419e22726be4d5ebbac5e471de000855533))
* **engine,app:** add an include switch for each cash event ([1a95617](https://github.com/davidski/retirement-flywheel/commit/1a9561756ddc79129d4dc9f1b3f055c3ad8a7fb4))
* **engine,app:** add an include switch for each inherited IRA ([330aa7a](https://github.com/davidski/retirement-flywheel/commit/330aa7af63b15b26c0fa456f5ec8eeaf0de53d40))
* **engine,app:** add an include switch for each QCD stream ([2156c28](https://github.com/davidski/retirement-flywheel/commit/2156c287fba0bb5d0ddce4aadf90a358d6f3bdec))
* **setup:** give the taxable account, IRAs, and withdrawals their own headings ([1ffb4ed](https://github.com/davidski/retirement-flywheel/commit/1ffb4edeeb89e6e46596782fd42b05654fd33fea))
* **setup:** group withdrawal settings, flatten Money in, show discount rate ([18ed06c](https://github.com/davidski/retirement-flywheel/commit/18ed06c929a764f12688f5f31ca9e6f923992e17))
* **setup:** lay out Taxes as federal, a per-state table, and tax law ([9eb5898](https://github.com/davidski/retirement-flywheel/commit/9eb5898d3c37a6a5e7d68efb2360e83943e79a4b))
* **setup:** order What you own as holdings, growth, contributions, withdrawals ([fd75dca](https://github.com/davidski/retirement-flywheel/commit/fd75dca0fdca7f80b6c2c19ca11afe5922ae9946))
* **setup:** regroup Setup into six groups ([9f647df](https://github.com/davidski/retirement-flywheel/commit/9f647dfb716b08105d81192aa53913288b8d6be2))
* **setup:** rework the Setup page into six groups ([61c1d1f](https://github.com/davidski/retirement-flywheel/commit/61c1d1fd37d095e818bf67efb7034ec649e3daf6))
* **setup:** show Alternate only when used, move rounding, label state copies ([d1ddd2a](https://github.com/davidski/retirement-flywheel/commit/d1ddd2ae9d25da131ef23527fc3355efe5482783))


### Bug Fixes

* **app:** give the QCD Include box an error slot and the event Include box its own row ([e3b3ede](https://github.com/davidski/retirement-flywheel/commit/e3b3edeefd0426a2155caea2844f780d4a8996d0))
* **app:** show the first cash shortfall, year runs, and quiet strip lines ([9e48a83](https://github.com/davidski/retirement-flywheel/commit/9e48a83d09ffb29f01a377c0509d44b8a5790579))
* **docker:** send the flywheel package to the build context ([ab4b8ba](https://github.com/davidski/retirement-flywheel/commit/ab4b8ba6905dcb082f6e04d396b77f0b760c61f6))
* **docker:** send the flywheel package to the build context ([9c72c26](https://github.com/davidski/retirement-flywheel/commit/9c72c26b86b7e8da09dab7b73f34d1901ec14698))
* **engine,app:** refuse an off IRA's baseline adjustment, keep empty-slot messages ([b525693](https://github.com/davidski/retirement-flywheel/commit/b525693b1d9283f14959435190361b306840debb))
* **engine,app:** refuse switched-off conversion targets and SPIA funding, check off slots ([1d56caa](https://github.com/davidski/retirement-flywheel/commit/1d56caa488b6872e2a9fee97f553f8a61373b14f))
* **engine:** index the joint standard deduction as twice single; keep M6 comparison exact ([9801081](https://github.com/davidski/retirement-flywheel/commit/9801081f0d308f0e012f46100ea03b8cf8bb08ab))
* **engine:** name the broken rule instead of dumping the whole scenario ([#88](https://github.com/davidski/retirement-flywheel/issues/88)) ([f77c3e7](https://github.com/davidski/retirement-flywheel/commit/f77c3e71022f7d6fe6a652ad4315a5ac0dcfe927))
* **engine:** stop reproducing RPM calculation and law errors under parity ([ec29b07](https://github.com/davidski/retirement-flywheel/commit/ec29b077af6f031726b068c5b742623b0b29a01e))
* **engine:** stop reproducing RPM v27 calculation and law errors under parity ([9ca9148](https://github.com/davidski/retirement-flywheel/commit/9ca9148cde942baa29c9f111021a6844be051d2b))
* **import:** hold only stretch inheritances at the current age from the start ([dee4459](https://github.com/davidski/retirement-flywheel/commit/dee445902b0f773946a73cbefac5a92b13abf092))
* **setup:** rename Taxable minimum to Minimum taxable balance ([da16119](https://github.com/davidski/retirement-flywheel/commit/da16119ecf90cad11a346da4c677f7e0f7208042))
* **web:** refuse to save over a scenario file changed on disk ([#87](https://github.com/davidski/retirement-flywheel/issues/87)) ([c136e61](https://github.com/davidski/retirement-flywheel/commit/c136e61e4507ae32278811dcf0ee6992bd0d07b0))


### Documentation

* **readme:** point to the renamed 13b anchor ([007bda9](https://github.com/davidski/retirement-flywheel/commit/007bda918df925fa29870855b9059f4df54ca0e8))
* **spec:** apply technical-writing review to sections 2, 12, and 13 ([f59fa09](https://github.com/davidski/retirement-flywheel/commit/f59fa093309fa563be3f809bf5ab3a6d71a7dbc7))
* **spec:** drop per-entry former-ID tags from 13b ([70be298](https://github.com/davidski/retirement-flywheel/commit/70be298cf5721d0cafd4fa6d1e20d73bcb397890))
* **spec:** explain how the golden comparison re-applies RPM's behavior ([7a2a0e4](https://github.com/davidski/retirement-flywheel/commit/7a2a0e40692b9d0c0178265550935820c11bdc60))
* **spec:** list RPM's include switches ([b7d2b49](https://github.com/davidski/retirement-flywheel/commit/b7d2b497c10926a05cd0733b24cebe33b9d30334))
* **spec:** list RPM's include switches and plan their Flywheel equivalents ([a5c071c](https://github.com/davidski/retirement-flywheel/commit/a5c071ca7a3cd808ad373fa09ec718b600e831f1))
* **spec:** mark the inherited IRA include switch done ([54fca9c](https://github.com/davidski/retirement-flywheel/commit/54fca9cc869513df46733b3549289cf3f2b8da4f))
* **spec:** reclassify RPM v27 quirks by error versus modeling choice ([0518e86](https://github.com/davidski/retirement-flywheel/commit/0518e863649cc73cfef86c736faf7fc00ae67803))
* **spec:** restate D4 and D6, scope the parity cases, split input mapping from V48 ([394e73b](https://github.com/davidski/retirement-flywheel/commit/394e73bf8943420e6c59c7d0771cf9ad768d5f78))
* **spec:** soften the wording of the 13b divergences ([8a2f2db](https://github.com/davidski/retirement-flywheel/commit/8a2f2db3e197860921a8653e46ef9bc993b17db6))


### Miscellaneous

* move app, engine and data under a flywheel package ([#85](https://github.com/davidski/retirement-flywheel/issues/85)) ([5004902](https://github.com/davidski/retirement-flywheel/commit/5004902bd2179c2c07efaf922a66bf0435a51b49))

## [0.3.0](https://github.com/davidski/retirement-flywheel/compare/v0.2.0...v0.3.0) (2026-12-30)


### Features

* **editor:** add excluded foreign income, entered ACA benchmarks, and heirs' returns ([#65](https://github.com/davidski/retirement-flywheel/issues/65)) ([1fa6bf3](https://github.com/davidski/retirement-flywheel/commit/1fa6bf36d07e72262277d2ff18adf6abd51e8625))
* **editor:** add RMD start age and Joint Life beneficiary inputs ([#61](https://github.com/davidski/retirement-flywheel/issues/61)) ([2a2fb6b](https://github.com/davidski/retirement-flywheel/commit/2a2fb6be99f0ff71bf202f9733c952f739a49c18))
* **engine:** show the RPM ACA eligibility flags, computed without the Medicare model ([#75](https://github.com/davidski/retirement-flywheel/issues/75)) ([4b7241f](https://github.com/davidski/retirement-flywheel/commit/4b7241fd180a0dfad9a7732ca0524da6e2080488))
* **tax:** schedule a federal tax-law change ([#72](https://github.com/davidski/retirement-flywheel/issues/72)) ([43e04a1](https://github.com/davidski/retirement-flywheel/commit/43e04a1444d1af8c997625769d463d0c88521b9f))
* **web:** add a Cash flow tab with scaled arrows and a balance table ([#63](https://github.com/davidski/retirement-flywheel/issues/63)) ([449dabf](https://github.com/davidski/retirement-flywheel/commit/449dabfb9aaf89ff693b71f83957be4d394ab51f))


### Bug Fixes

* **editor:** name the inputs the editor cannot show and reload scenarios changed on disk ([#58](https://github.com/davidski/retirement-flywheel/issues/58)) ([0fdf5ed](https://github.com/davidski/retirement-flywheel/commit/0fdf5ed94cb4a75c6f6e4dfddf082f5ace77d122))
* **setup:** address the Setup design review ([#78](https://github.com/davidski/retirement-flywheel/issues/78)) ([8bd5a76](https://github.com/davidski/retirement-flywheel/commit/8bd5a760ee77b277b07138cb3e381b2a17c8ae9a))
* **setup:** lay out Taxes in two columns and fix Setup alignment ([#77](https://github.com/davidski/retirement-flywheel/issues/77)) ([69c18cb](https://github.com/davidski/retirement-flywheel/commit/69c18cb402211cd214a1fbcc0d0b580354230bf5))
* **setup:** put units in the Social Security and income table headings ([#83](https://github.com/davidski/retirement-flywheel/issues/83)) ([d430b17](https://github.com/davidski/retirement-flywheel/commit/d430b1773e2db7410722587da5381850e7dac67e))
* **ui:** simplify the exclude-taxes hint and hide tax-only inputs ([#60](https://github.com/davidski/retirement-flywheel/issues/60)) ([f71d3ea](https://github.com/davidski/retirement-flywheel/commit/f71d3eaf3f4150de63bc6b6a1b04ae4dccbd0152))
* **web:** drop the scenario folder from the footer and centre its links ([#81](https://github.com/davidski/retirement-flywheel/issues/81)) ([cb77527](https://github.com/davidski/retirement-flywheel/commit/cb775279bbdef5994220158c6186dcd80046839b))


### Documentation

* label the example's conversion result as specific to its assumptions ([#82](https://github.com/davidski/retirement-flywheel/issues/82)) ([693e4fd](https://github.com/davidski/retirement-flywheel/commit/693e4fd49dfda1c53231997fe615468f4a259cfa))
* rewrite the tax-law change note and refresh the README screenshots ([#79](https://github.com/davidski/retirement-flywheel/issues/79)) ([7bc36cd](https://github.com/davidski/retirement-flywheel/commit/7bc36cdd43cb45428868273c56ee99832717acf2))
* **spec:** drop Social Security bend points from the reference data list ([#66](https://github.com/davidski/retirement-flywheel/issues/66)) ([bf48e13](https://github.com/davidski/retirement-flywheel/commit/bf48e13ed485178ea62c52c1db3dcbdee54a1dd6))
* **spec:** openpyxl is a required dependency, not an optional extra ([#62](https://github.com/davidski/retirement-flywheel/issues/62)) ([9fb1aa6](https://github.com/davidski/retirement-flywheel/commit/9fb1aa67900e581a45e551548db327e40ce02d6b))
* **spec:** point portfolio change by kind and net cash flow at the Cash flow tab ([#76](https://github.com/davidski/retirement-flywheel/issues/76)) ([da82f57](https://github.com/davidski/retirement-flywheel/commit/da82f573a49abeea6f22b411c127a3ef2cdbdc65))
* trim the README feature list to the main features ([#80](https://github.com/davidski/retirement-flywheel/issues/80)) ([4579299](https://github.com/davidski/retirement-flywheel/commit/45792997cdd9701231d6314317ba7f796c4c8433))


### Dependencies

* **deps:** pin ghcr.io/astral-sh/uv docker tag to 864fec3 ([#69](https://github.com/davidski/retirement-flywheel/issues/69)) ([aea29f3](https://github.com/davidski/retirement-flywheel/commit/aea29f31f105487022bd3843cb1fb115fa6448c5))
* **deps:** update renovatebot/github-action action to v48.0.3 ([#70](https://github.com/davidski/retirement-flywheel/issues/70)) ([7259b01](https://github.com/davidski/retirement-flywheel/commit/7259b014d3391628a65cbb91dd16243cb93d069f))

## [0.2.0](https://github.com/davidski/retirement-flywheel/compare/v0.1.0...v0.2.0) (2026-12-30)


### Features

* add headless flywheel run and an agent skill to read its results ([#49](https://github.com/davidski/retirement-flywheel/issues/49)) ([185fae8](https://github.com/davidski/retirement-flywheel/commit/185fae8c255416007515617840cacf4dc89bd7de))
* **compare:** compare scenarios over the years they share ([#48](https://github.com/davidski/retirement-flywheel/issues/48)) ([f975cc0](https://github.com/davidski/retirement-flywheel/commit/f975cc0d7c593e15a77157edfb55326853c9f878))
* Docker image published to GHCR ([caa0a3e](https://github.com/davidski/retirement-flywheel/commit/caa0a3e60ce8f88d542c51505d8afeb3ff15c6f3))
* Docker image published to GHCR (:latest from main, version tag on release) ([0b7da08](https://github.com/davidski/retirement-flywheel/commit/0b7da08acd706ebcd17c89b15f3ab1d296e0a77a))
* **engine:** average-cost basis for the taxable account ([#27](https://github.com/davidski/retirement-flywheel/issues/27)) ([dd99922](https://github.com/davidski/retirement-flywheel/commit/dd99922f35a03d90aae1d834d6fc7961add08d18))
* **import:** import RPM cash inheritances, asset sales, and expenditures as one-time events ([#19](https://github.com/davidski/retirement-flywheel/issues/19)) ([f1791a3](https://github.com/davidski/retirement-flywheel/commit/f1791a3615063402eea1b5837c035ded747de446))
* **web:** add Save as… to the scenario editor ([#38](https://github.com/davidski/retirement-flywheel/issues/38)) ([5e2b28a](https://github.com/davidski/retirement-flywheel/commit/5e2b28a5c53cc850497b026cf547553aa23d3ba6))
* **web:** allow extra hosts via FLYWHEEL_ALLOWED_HOSTS for reverse-proxy deploys ([#5](https://github.com/davidski/retirement-flywheel/issues/5)) ([be83997](https://github.com/davidski/retirement-flywheel/commit/be83997ed2c3653e11b62ac9d66538e8ee10da43))
* **web:** Discard changes reverts a scenario to its last save ([#9](https://github.com/davidski/retirement-flywheel/issues/9)) ([5a7f910](https://github.com/davidski/retirement-flywheel/commit/5a7f9106eab41c1da9ea8120b8341825fac3cd9c))
* **web:** download full results as JSON and every year-by-year column as CSV ([#31](https://github.com/davidski/retirement-flywheel/issues/31)) ([dedef4f](https://github.com/davidski/retirement-flywheel/commit/dedef4f7917e1d98d71de5e16e078b51ba9b3ef6))
* **web:** show the running version in the footer ([#25](https://github.com/davidski/retirement-flywheel/issues/25)) ([5d364fa](https://github.com/davidski/retirement-flywheel/commit/5d364fa13262e5c5303cc2e1c12087c3710857fb))


### Bug Fixes

* **compare:** give a compared scenario its ending present value under parity ([#45](https://github.com/davidski/retirement-flywheel/issues/45)) ([578a4ab](https://github.com/davidski/retirement-flywheel/commit/578a4abe2a1973c9b6b80b2c0cb1eb0d3cb6431a))
* **engine:** use the lookback return's filing status for IRMAA after a death ([#23](https://github.com/davidski/retirement-flywheel/issues/23)) ([7ebf424](https://github.com/davidski/retirement-flywheel/commit/7ebf42497fb7e690b149f29e5f12abd6e9f630d4))
* keep imports editable when percentages have more than two decimals ([#47](https://github.com/davidski/retirement-flywheel/issues/47)) ([7f5e289](https://github.com/davidski/retirement-flywheel/commit/7f5e2891ab15e8c055db182ebb2b2d054fddb687))
* **skill:** quote the flywheel skill description so its YAML parses ([#50](https://github.com/davidski/retirement-flywheel/issues/50)) ([cd2fa5c](https://github.com/davidski/retirement-flywheel/commit/cd2fa5c62caffe23754e2e19b64c7a488ac8759f))
* store percentages to two decimals and round imported RPM shares as RPM does ([#43](https://github.com/davidski/retirement-flywheel/issues/43)) ([22a6e23](https://github.com/davidski/retirement-flywheel/commit/22a6e23f3a0e03b6a7b167136dd47e5eb7ccf4f1))
* **tax:** count excluded foreign income in the NIIT threshold MAGI ([#22](https://github.com/davidski/retirement-flywheel/issues/22)) ([c63a7f8](https://github.com/davidski/retirement-flywheel/commit/c63a7f897eebd49d57fc88f513d4397df6c7a1b5))
* **web:** align Social Security cut rows on error; rename full retirement age ([#40](https://github.com/davidski/retirement-flywheel/issues/40)) ([40ff73c](https://github.com/davidski/retirement-flywheel/commit/40ff73cb0c0c270741e702149c0ca654d7587080))
* **web:** follow the browser's 16px base and use two secondary text sizes ([#12](https://github.com/davidski/retirement-flywheel/issues/12)) ([266ee19](https://github.com/davidski/retirement-flywheel/commit/266ee195957ca9f58c7bb3f575c230230a484054))
* **web:** hide person 2 Social Security cells directly so a single's table lines up ([#20](https://github.com/davidski/retirement-flywheel/issues/20)) ([2daea68](https://github.com/davidski/retirement-flywheel/commit/2daea68056d92b770c6e3bdfbaabbdf9cc6835b3))
* **web:** hide prior-year Medicare MAGI unless someone is 65 in the first two plan years ([#41](https://github.com/davidski/retirement-flywheel/issues/41)) ([d67801b](https://github.com/davidski/retirement-flywheel/commit/d67801b69a95524f05cc491fe364fd4300268c8a))
* **web:** keep account owner selects a constant width inside their column ([#35](https://github.com/davidski/retirement-flywheel/issues/35)) ([040f643](https://github.com/davidski/retirement-flywheel/commit/040f6439fb5afe834dfbc1a715dbcd28e1bef76d))
* **web:** keep the QCD offset inputs beside their labels ([#44](https://github.com/davidski/retirement-flywheel/issues/44)) ([d6cd52e](https://github.com/davidski/retirement-flywheel/commit/d6cd52e452dd6edcca9bd35f4d19c4c895b3e8bc))
* **web:** keep the results strip heading on its own row ([#13](https://github.com/davidski/retirement-flywheel/issues/13)) ([547d18b](https://github.com/davidski/retirement-flywheel/commit/547d18b3cb0e8947a7c772bd3f4f0e7a4c13c8b4))
* **web:** label summary strip figures precisely and discount heirs' tax to present value ([#29](https://github.com/davidski/retirement-flywheel/issues/29)) ([6c0b907](https://github.com/davidski/retirement-flywheel/commit/6c0b907bcf68138923b281cb918b7dc9a20b7cc0))
* **web:** list workbook import notes one per line under a neutral heading ([#18](https://github.com/davidski/retirement-flywheel/issues/18)) ([85eda4c](https://github.com/davidski/retirement-flywheel/commit/85eda4c02bc35df558f9087ec9aec76e33b8fd20))
* **web:** move the Social Security tax-free year to Taxes and say what it does ([#14](https://github.com/davidski/retirement-flywheel/issues/14)) ([6b9640c](https://github.com/davidski/retirement-flywheel/commit/6b9640c09bda2c0ff04d764b5c7dad2b2ee1dca4))
* **web:** name chart series in the key only, and leave out empty ones ([#15](https://github.com/davidski/retirement-flywheel/issues/15)) ([fd190be](https://github.com/davidski/retirement-flywheel/commit/fd190be43d890e141dc59f02a56bdb3f61590fc1))
* **web:** relabel Person 2 account owner when People changes ([#33](https://github.com/davidski/retirement-flywheel/issues/33)) ([4e58212](https://github.com/davidski/retirement-flywheel/commit/4e58212a731664fd96648775c5d43cceb4839175))
* **web:** rename the baseline comparison section to Results and comparison ([#16](https://github.com/davidski/retirement-flywheel/issues/16)) ([4a880e9](https://github.com/davidski/retirement-flywheel/commit/4a880e9000f5c79f975e977d2d8619c338652479))
* **web:** rename the Withdrawals chart group and explain the withdrawal rate ([#11](https://github.com/davidski/retirement-flywheel/issues/11)) ([9703be7](https://github.com/davidski/retirement-flywheel/commit/9703be70281b197893d411778464a00bbb310359))
* **web:** say permanently in the scenario delete confirmation ([#37](https://github.com/davidski/retirement-flywheel/issues/37)) ([4c89dab](https://github.com/davidski/retirement-flywheel/commit/4c89dab98f371d1fbf9cd29f815c10d6a9d9a679))
* **web:** setup placement, Bracket growth, and full retirement age input ([#8](https://github.com/davidski/retirement-flywheel/issues/8)) ([33ad06b](https://github.com/davidski/retirement-flywheel/commit/33ad06bde28285c03d1f3136fba2b0d1c416b16d))
* **web:** show table errors in a full-width row under the row ([#7](https://github.com/davidski/retirement-flywheel/issues/7)) ([e94d7af](https://github.com/davidski/retirement-flywheel/commit/e94d7af75a8d3b2518e68cd5fb242f1f5244219b))
* **web:** skip error updates for fields with no error slot ([#17](https://github.com/davidski/retirement-flywheel/issues/17)) ([d417150](https://github.com/davidski/retirement-flywheel/commit/d417150872387d4c5e514a26e7e61087c02ce1a5))
* **web:** sort scenario names without regard to case ([#46](https://github.com/davidski/retirement-flywheel/issues/46)) ([6ea43a5](https://github.com/davidski/retirement-flywheel/commit/6ea43a593fda23becd299f87e8324c49456b3685))
* **web:** tighten setup guidance, split Social Security notes, group heirs' tax ([#10](https://github.com/davidski/retirement-flywheel/issues/10)) ([113b68e](https://github.com/davidski/retirement-flywheel/commit/113b68ef69ce0411abdd5aaf8f1f5c75d74b8725))


### Performance Improvements

* **engine:** parse each tax data file once and reuse year data within a projection ([#28](https://github.com/davidski/retirement-flywheel/issues/28)) ([087fc26](https://github.com/davidski/retirement-flywheel/commit/087fc26aac791c1ef66e852455a28e3c62826d06))


### Documentation

* add a getting-started walkthrough of the example couple ([#34](https://github.com/davidski/retirement-flywheel/issues/34)) ([c966e18](https://github.com/davidski/retirement-flywheel/commit/c966e18cd1ca5450f4432324fdf6ef027b440ed0))
* caution about rounding near ACA and IRMAA cliffs ([#24](https://github.com/davidski/retirement-flywheel/issues/24)) ([31e0b17](https://github.com/davidski/retirement-flywheel/commit/31e0b171f55a736e0335fc56512bbc74bd625f15))
* install the agent skill with npx skills add and list just validate-pe ([#51](https://github.com/davidski/retirement-flywheel/issues/51)) ([463bcd2](https://github.com/davidski/retirement-flywheel/commit/463bcd20b46ff9b46af81bc4de547ded50692572))
* put the agent caution first and add skill usage, update, and remove steps ([#53](https://github.com/davidski/retirement-flywheel/issues/53)) ([83065fd](https://github.com/davidski/retirement-flywheel/commit/83065fd109ca939092ab4ea34c8bd816df1d5eea))
* **readme:** lead features with sweep, ACA, validation, and RPM import ([#32](https://github.com/davidski/retirement-flywheel/issues/32)) ([1375e11](https://github.com/davidski/retirement-flywheel/commit/1375e11033ade329b4dc219090b3414f62a4ecb4))
* show the agent data caution as a callout ([#52](https://github.com/davidski/retirement-flywheel/issues/52)) ([e9ce523](https://github.com/davidski/retirement-flywheel/commit/e9ce52363be10546374da413c3e36f07fc97c1fb))
* **spec:** note the strip discounts heirs' tax as the sweep does ([#30](https://github.com/davidski/retirement-flywheel/issues/30)) ([ca0b49a](https://github.com/davidski/retirement-flywheel/commit/ca0b49a3bf0c2adf3415ed066724d562579fa27b))
* tighten README intro, add programmatic use, clarify not-advice wording ([#21](https://github.com/davidski/retirement-flywheel/issues/21)) ([ad28646](https://github.com/davidski/retirement-flywheel/commit/ad28646cd753486aaed79c8423b3521685c9f9a7))
* **web:** reword the taxable cost basis note without the semicolon ([#36](https://github.com/davidski/retirement-flywheel/issues/36)) ([7ef92b5](https://github.com/davidski/retirement-flywheel/commit/7ef92b56491c739945b8d9432c11cebae53edcd1))
* **web:** split the withdrawals note and drop its semicolons ([#42](https://github.com/davidski/retirement-flywheel/issues/42)) ([ce23b01](https://github.com/davidski/retirement-flywheel/commit/ce23b0167ef47fda2e198b8649bac1a1f51885f9))
