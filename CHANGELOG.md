# Changelog

## [0.8.0](https://github.com/davidski/retirement-flywheel/compare/v0.7.0...v0.8.0) (2027-01-02)


### Features

* several Roth conversion limits, each with its own ages ([#211](https://github.com/davidski/retirement-flywheel/issues/211)) ([f989c55](https://github.com/davidski/retirement-flywheel/commit/f989c55d352df5e4a0a8181c5b9963bdd3dfce1a))
* **web:** compare targets on the Roth conversions tab ([#216](https://github.com/davidski/retirement-flywheel/issues/216)) ([cc1698d](https://github.com/davidski/retirement-flywheel/commit/cc1698d8d2cbcb89d231b4b0c522f77fba9728b2))
* **web:** copy or download the year table as shown, and link to the downloads ([#222](https://github.com/davidski/retirement-flywheel/issues/222)) ([1bbdef9](https://github.com/davidski/retirement-flywheel/commit/1bbdef9512f2cc7b73e62707e01a46e1d3ff041c))
* **web:** open scenarios by name and move their actions into a menu ([3c92188](https://github.com/davidski/retirement-flywheel/commit/3c92188f0f9c54000287179f43b716d3816729ae))
* **web:** put the Roth conversions table first, settings beside it ([#217](https://github.com/davidski/retirement-flywheel/issues/217)) ([087ba8e](https://github.com/davidski/retirement-flywheel/commit/087ba8eb1a0e3ff510c7d2ee396ff8a24cae2317))
* **web:** show the taxable account's earnings as on a 1099 in Year detail's tax return ([#226](https://github.com/davidski/retirement-flywheel/issues/226)) ([0eecee0](https://github.com/davidski/retirement-flywheel/commit/0eecee06d193f34c55e73ade4c5dcb12aaa7e96d))
* **web:** split the Roth conversions tab into numbered steps ([#208](https://github.com/davidski/retirement-flywheel/issues/208)) ([ad24355](https://github.com/davidski/retirement-flywheel/commit/ad243557118d44d2f4a51c2dd80e06afb1019b96))


### Bug Fixes

* **docker:** copy README and LICENSE so the project installs ([#218](https://github.com/davidski/retirement-flywheel/issues/218)) ([3151a4b](https://github.com/davidski/retirement-flywheel/commit/3151a4b7594df475fcb716fc14c8da9baec5e808))
* **import:** keep RPM's entered conversions to the cent ([#225](https://github.com/davidski/retirement-flywheel/issues/225)) ([be5a8a8](https://github.com/davidski/retirement-flywheel/commit/be5a8a8096a6c9ced5aac6b828c3fb66a9e89be5))
* **rpm:** clamp imported earnings shares to 0-1 instead of failing ([#203](https://github.com/davidski/retirement-flywheel/issues/203)) ([c4ff610](https://github.com/davidski/retirement-flywheel/commit/c4ff610e1d1d580f01cd443ae0b83ca8ef07eac4))
* **web:** align step 2's fields with step 1's by putting each target's × on its header line ([#219](https://github.com/davidski/retirement-flywheel/issues/219)) ([11df143](https://github.com/davidski/retirement-flywheel/commit/11df1439fd809c164977058c1e1ea0471210e095))
* **web:** reserve scrollbar gutter so views do not shift ([#221](https://github.com/davidski/retirement-flywheel/issues/221)) ([d81d96d](https://github.com/davidski/retirement-flywheel/commit/d81d96d2ea6a92e6cc5884ee0a64758c97e846b1))
* **web:** scroll only the accounts table on year detail ([#215](https://github.com/davidski/retirement-flywheel/issues/215)) ([91cb19e](https://github.com/davidski/retirement-flywheel/commit/91cb19e13e8217688695a43e10a0189a6b0f9866))
* **web:** show dev | &lt;sha&gt; in the footer for builds without a release version ([3c92188](https://github.com/davidski/retirement-flywheel/commit/3c92188f0f9c54000287179f43b716d3816729ae))
* **web:** show thousands separators in the Converted inputs ([3c92188](https://github.com/davidski/retirement-flywheel/commit/3c92188f0f9c54000287179f43b716d3816729ae))
* **web:** treat a blank per-year conversion cell as not set ([#210](https://github.com/davidski/retirement-flywheel/issues/210)) ([aae8216](https://github.com/davidski/retirement-flywheel/commit/aae8216bc7d5231d5defb376bfca5f6434bf5ca2))


### Performance Improvements

* **engine:** skip deep copy of year data in ACA applicable percentage ([#207](https://github.com/davidski/retirement-flywheel/issues/207)) ([5812cb1](https://github.com/davidski/retirement-flywheel/commit/5812cb157b18265a52fe9ee4828ab87fec466e83))


### Documentation

* cover Windows and pip-installed pipx in PATH guidance ([#209](https://github.com/davidski/retirement-flywheel/issues/209)) ([36c22f0](https://github.com/davidski/retirement-flywheel/commit/36c22f0558533d7e845011b94c6477dc56afa7c7))
* explain switching a GitHub install to the PyPI release ([#227](https://github.com/davidski/retirement-flywheel/issues/227)) ([6ed9a4f](https://github.com/davidski/retirement-flywheel/commit/6ed9a4fdb6506f5d23f38bff8f411de2365f52e1))
* install from PyPI instead of git ([#214](https://github.com/davidski/retirement-flywheel/issues/214)) ([57b4d9f](https://github.com/davidski/retirement-flywheel/commit/57b4d9f2830039e8d20d836c3373c867542e352a))
* make the PATH step part of installing ([#224](https://github.com/davidski/retirement-flywheel/issues/224)) ([61fe463](https://github.com/davidski/retirement-flywheel/commit/61fe4632b8c7a51d854427941ef7cd98aa0a252e))
* note git requirement and Linux PATH setup ([#205](https://github.com/davidski/retirement-flywheel/issues/205)) ([6be97b4](https://github.com/davidski/retirement-flywheel/commit/6be97b4eebdd51d305b86a20a5769ae3ed600fdd))
* refresh screenshots and the year table guide for 0.8.0 ([#229](https://github.com/davidski/retirement-flywheel/issues/229)) ([1bf249b](https://github.com/davidski/retirement-flywheel/commit/1bf249bac3a94a758637e40c7143e0c6022e049c))
* **web:** say what each taxable earnings share is a share of ([#228](https://github.com/davidski/retirement-flywheel/issues/228)) ([49af446](https://github.com/davidski/retirement-flywheel/commit/49af4465fd14bf18a7ae1aaf612c794bd09bf18a))


### Dependencies

* **deps:** update actions/create-github-app-token action to v3.5.0 ([#206](https://github.com/davidski/retirement-flywheel/issues/206)) ([b149829](https://github.com/davidski/retirement-flywheel/commit/b1498299266c7a602ba7e68f3159cedd2893def2))

## [0.7.0](https://github.com/davidski/retirement-flywheel/compare/v0.6.0...v0.7.0) (2027-01-01)


### Features

* **app:** keep scenarios in %LOCALAPPDATA% on Windows ([7ace648](https://github.com/davidski/retirement-flywheel/commit/7ace6480afcdda973de9ecc488749d327d35c662))
* **app:** show the taxable share of Social Security in the chart's tooltip ([c7df6d3](https://github.com/davidski/retirement-flywheel/commit/c7df6d376ebc8f09e8598849855826e7053ee333))
* claiming age in years and months, placed by an optional birth month ([4a4318d](https://github.com/davidski/retirement-flywheel/commit/4a4318d2a90fffcc8e05b7bd624c2b9237381d5a))
* **engine:** date the early-withdrawal penalty's 59½ by birth month ([6ff6c14](https://github.com/davidski/retirement-flywheel/commit/6ff6c141acb88d1aba111cc1ea4c435fc681f71a))
* **engine:** model the 10% early-withdrawal penalty and warn on early Roth draws ([134c60d](https://github.com/davidski/retirement-flywheel/commit/134c60d7a804fc9a200d81a4554e2c24241acb6c))
* **engine:** model the conversion five-year rule for the conversion account ([447d023](https://github.com/davidski/retirement-flywheel/commit/447d0230ba8efb8e87aa235d8ae4fa136c2dd195))
* **import:** import inherited IRA scheduled withdrawals from RPM ([9fa443e](https://github.com/davidski/retirement-flywheel/commit/9fa443e3b95f5f14b1e2e4e941c0bc215aa63d8c))
* **import:** import RPM base-case withdrawal adjustments ([d31f42a](https://github.com/davidski/retirement-flywheel/commit/d31f42a35587594485814d1d635419bd31ccc80e))
* **import:** import RPM's SPIA, with parity quirk P20 for its uncapped exclusion ([66d170d](https://github.com/davidski/retirement-flywheel/commit/66d170d89a9efe58dca265a89fac621fedb74f7c))


### Bug Fixes

* **app:** balance the Year detail columns across screen widths ([00fb0d8](https://github.com/davidski/retirement-flywheel/commit/00fb0d890b9a8281276f6cc5c25fb3dfd8688846))
* **app:** credit conversions in the Results headline only when nothing else differs from the baseline ([005f0a4](https://github.com/davidski/retirement-flywheel/commit/005f0a46dd36b913f5846e6d921eb68416943c26))
* **app:** drop the Setup note that results recalculate as you type ([f514c16](https://github.com/davidski/retirement-flywheel/commit/f514c16086467f472c368ea149bc2a9a3b148b55))
* **app:** even out the dark chart palette's lightness and match the plan colour to the first series ([7b05c6c](https://github.com/davidski/retirement-flywheel/commit/7b05c6c7b5dee042a98c4109a7f3d43a8d5515bb))
* **app:** format saved date without non-portable %-d ([538ff97](https://github.com/davidski/retirement-flywheel/commit/538ff973092c682f33033b25272452b55f5284a9))
* **app:** name the field each Who and when note is about ([68ff44a](https://github.com/davidski/retirement-flywheel/commit/68ff44a4b71326cab5fb714215c2268eb8c69ebb))
* **app:** put each Who and when note under the fields it explains ([614a165](https://github.com/davidski/retirement-flywheel/commit/614a165e2919273deba142809b7906b194f1b289))
* **app:** say an early Roth draw's year began before 59½, not the whole draw ([3d3c972](https://github.com/davidski/retirement-flywheel/commit/3d3c97219b091a86eb3549b8d4ae147676b1e76a))
* **app:** tie the Social Security table's row notes to their inputs; set the editor's note rules in SPEC ([a7301bc](https://github.com/davidski/retirement-flywheel/commit/a7301bca981b3477348481d16bedb8d81d7ea4bb))
* **app:** tie the Who and when notes to their fields for screen readers ([36d099d](https://github.com/davidski/retirement-flywheel/commit/36d099dd236960503e1794f584304f50d197e65b))
* **engine:** judge the early Roth warning on the effective owner, so a survivor is covered ([737ee8b](https://github.com/davidski/retirement-flywheel/commit/737ee8b20ffdd3f5ecf9f5ad6d95d952246bbc16))
* **engine:** name the bad value when a Literal field is outside its set ([09d3e01](https://github.com/davidski/retirement-flywheel/commit/09d3e01a3d32eec4203661df250fd84e7fbc2ba2))
* **engine:** settle an automatic withdrawal that alternates between two rounded amounts at the larger ([80e9626](https://github.com/davidski/retirement-flywheel/commit/80e9626c66ef929bfdbe29c322fd5c2347676d1c))
* **import:** leave out a SPIA funded from person 2's IRA, start a blank start age at purchase ([367c1d3](https://github.com/davidski/retirement-flywheel/commit/367c1d3228dd1342329cf2701e9dddce239d9394))
* **import:** leave out a SPIA person 1 dies before buying, or with cells the engine refuses ([3d144e2](https://github.com/davidski/retirement-flywheel/commit/3d144e201b51de4dfe10b746dd1b3e03c9e49df5))
* run on Windows: import uploads from memory, read files as UTF-8, refuse device names ([6bab054](https://github.com/davidski/retirement-flywheel/commit/6bab05421b8cb17a81613706b8509db7fe83d748))


### Performance Improvements

* **engine:** cache year_data and type hints; drop the app's data_for plumbing ([a5a2c75](https://github.com/davidski/retirement-flywheel/commit/a5a2c7578ace795e60acfeef8c38ed10476b7a2a))


### Documentation

* claiming age in years and months, birth month ([fae8ca3](https://github.com/davidski/retirement-flywheel/commit/fae8ca3b4bdb1c0e0ca2f8598aa5624a5fc5045e))
* document the birth-month early-withdrawal penalty ([7a7bff3](https://github.com/davidski/retirement-flywheel/commit/7a7bff38f89e009c0bef60d5fb52a733f3130c27))
* **engine:** shorten the taxable_basis comment ([4dcb657](https://github.com/davidski/retirement-flywheel/commit/4dcb657eb78934037c4041b991e29106f4a33acd))
* fix the birth-month and claim-months import notes; drop the unused range readout ([1a6292c](https://github.com/davidski/retirement-flywheel/commit/1a6292cc226a2c857ca1a927a0ba555c6aaf3f99))
* list what the model leaves out in VALIDATION.md ([52852f8](https://github.com/davidski/retirement-flywheel/commit/52852f879ea4b996a3f14a59410a8b7bb248d7a8))
* note that the year-based 59 1/2 rule errs both ways by birth month ([1a950cf](https://github.com/davidski/retirement-flywheel/commit/1a950cfeea0a54799297c4001091c7f7f687b3a7))
* note the pending birth-month refinement of the 59 1/2 rule ([00c4813](https://github.com/davidski/retirement-flywheel/commit/00c48139ee9fce6cd5fac2bea83a906824eff89b))
* **parameters:** realign the accounts table ([045228b](https://github.com/davidski/retirement-flywheel/commit/045228b17796d7d8a4c3fa76abbb0394643caba0))
* **readme:** mention the early-withdrawal penalty in Tax-aware projections ([de51937](https://github.com/davidski/retirement-flywheel/commit/de51937a25ce5055611f3bf0d1015b1c0a5512b7))
* **readme:** shorten the early-withdrawal penalty mention ([7fcd9da](https://github.com/davidski/retirement-flywheel/commit/7fcd9dafa0f1e33919544a0a18d1302b2c44165b))
* refresh the Setup screenshot for 0.7.0 ([2c8fac1](https://github.com/davidski/retirement-flywheel/commit/2c8fac173b04199f230fb29197133e0177f052b3))
* show the validate-pe flags in the results table ([3f609e1](https://github.com/davidski/retirement-flywheel/commit/3f609e19229e7a421929324538b1da23e01ece82))
* **spec:** claiming ages in years and months, placed by an optional birth month ([eb99497](https://github.com/davidski/retirement-flywheel/commit/eb994978ea6a073ea24713a9a270aa0cac8bf8c2))
* **spec:** clarify conversion-account draw cap and layer losses ([2e102cb](https://github.com/davidski/retirement-flywheel/commit/2e102cb081caa3b569964d6eafb863b2fca2820f))
* **spec:** drop the stray comma in the not-imported list ([12d8194](https://github.com/davidski/retirement-flywheel/commit/12d8194fb4987f6f1c37b5ee1dc2f3edd50a7b4a))
* **spec:** explain why the measure is called Value of conversions ([fcf3c92](https://github.com/davidski/retirement-flywheel/commit/fcf3c924bb60fb4c64d44495aabae65348aeec5d))
* specify the early-withdrawal penalty (SPEC 8.4, P19) with a golden example ([a1e4f35](https://github.com/davidski/retirement-flywheel/commit/a1e4f35bcad43f1cd5c7680d344359d5ecf97a7f))
* **spec:** keep the alternate set's claiming age when upgrading older files ([a65a8e9](https://github.com/davidski/retirement-flywheel/commit/a65a8e947c31ebc56b1f95998454b7664b8fbe45))
* **spec:** match SPEC to the code's cash flows, NII, events, sweep, state tax, and web app ([9dff005](https://github.com/davidski/retirement-flywheel/commit/9dff005e50b4e766fc984ef1eb11afce448b8a5e))
* **spec:** match the baseline colour to the stylesheet ([82cb8dd](https://github.com/davidski/retirement-flywheel/commit/82cb8dd0c3e6bf4701f7c814f0f52c3729a25119))
* **spec:** model the conversion five-year rule for the conversion account ([8c92192](https://github.com/davidski/retirement-flywheel/commit/8c921928f50f13dca8ac8b069c4c7a86896fc611))
* **spec:** note that the early-withdrawal penalty does not use the birth month yet ([030b035](https://github.com/davidski/retirement-flywheel/commit/030b035fcc2309c1854d98cd8ca9108faf1806fc))
* **spec:** record the decision not to build a claiming-age sweep ([c904a06](https://github.com/davidski/retirement-flywheel/commit/c904a06106a35b39acff3ea68fcfdd7e02c84161))
* **spec:** state the import's alternate-block birth month and changed flag ([f57f623](https://github.com/davidski/retirement-flywheel/commit/f57f62306ec9e0990e0ece79df19725593536963))
* **spec:** take the birth month from the alternate set when only it has a benefit ([d71cf5c](https://github.com/davidski/retirement-flywheel/commit/d71cf5cab2ca363d684b7a3f54afaeb5258cfbad))
* **spec:** tie the penalty's owner to the RMD age rule, not the schedule ([c5114e4](https://github.com/davidski/retirement-flywheel/commit/c5114e45feb50db376db347f85f5338e4fd32d1f))
* use named flags for validate-pe in VALIDATION.md ([c5c8832](https://github.com/davidski/retirement-flywheel/commit/c5c8832a8ff1526d4cd5ba97f15fae9f559d1cfa))
* **validation:** describe what RPM covers instead of listing checks as missing ([b00123d](https://github.com/davidski/retirement-flywheel/commit/b00123d23b44529ced4819b6bf467e3fbfb7ea1c))

## [0.6.0](https://github.com/davidski/retirement-flywheel/compare/v0.5.0...v0.6.0) (2027-01-01)


### ⚠ BREAKING CHANGES

* **engine:** treat a blank taxable cost basis as the opening balance
* **cli:** `flywheel run` output moves under `results`; read `.results.diff` instead of `.diff`.

### Features

* **app:** call the strip and sweep net measure Value of conversions ([16163ac](https://github.com/davidski/retirement-flywheel/commit/16163ac9197110be2175b833367c19d759ad9621))
* **app:** run the default test targets when the Test targets tab opens ([c051e25](https://github.com/davidski/retirement-flywheel/commit/c051e2500904447199d56dd9f20dfd315dc428d7))
* **cashflow:** previous and next year links beside Show, as on Year detail ([3a1acac](https://github.com/davidski/retirement-flywheel/commit/3a1acac496c0eb1270f4c261d983d576449d5e51))
* **cashflow:** step between the whole plan and the first year ([2fe80f4](https://github.com/davidski/retirement-flywheel/commit/2fe80f4d469da2837b8033cb445ed1ca3f746046))
* **cli:** wrap `flywheel run` output in the versioned results envelope ([7db8f96](https://github.com/davidski/retirement-flywheel/commit/7db8f96bb9e19f2477b1997876ccae3b8d7243cb))
* **compare:** colour every unfavourable difference the same way ([2527844](https://github.com/davidski/retirement-flywheel/commit/2527844980822637d915105f98878cb5fcc3cf78))
* **engine:** prepare scenario files for a frozen schema ([2c9b7d2](https://github.com/davidski/retirement-flywheel/commit/2c9b7d25c0da32a43e811adc73c92943d7eece88))
* **engine:** treat a blank taxable cost basis as the opening balance ([d3519f2](https://github.com/davidski/retirement-flywheel/commit/d3519f2395ad0b85148203e0a724b134786fe7a2))
* **import:** read the alternative Social Security set and QCD streams from RPM workbooks ([2110012](https://github.com/davidski/retirement-flywheel/commit/2110012fae1c0d74b257ccc989b25122928f0f44))
* **import:** warn that RPM compatibility is on and tidy the import report ([b1c6f0e](https://github.com/davidski/retirement-flywheel/commit/b1c6f0e2cdf4167175466d7bd66c064cc8567a34))
* **results:** headline the net after all taxes and when the conversions pay off ([d288c28](https://github.com/davidski/retirement-flywheel/commit/d288c28402e7778ce0527de9cf734c37f1d3b214))
* **results:** toggle each chart between plan and baseline on shared axes ([69acb5a](https://github.com/davidski/retirement-flywheel/commit/69acb5a7f026eec6560081e2c12500919dbc393a))
* **strip:** headline ending portfolio less heirs' tax and add break-even age ([88e8a5e](https://github.com/davidski/retirement-flywheel/commit/88e8a5e759fe96ceb9f0412189b55b3a404a8eb4))


### Bug Fixes

* **app:** drop "(RPM flag)" from the ACA-eligible years label ([39d6cf3](https://github.com/davidski/retirement-flywheel/commit/39d6cf3217e7a9d455033a0c9ed3db171fce6e1a))
* **app:** drop the undistributed-share sentence from the cost basis note ([a0e89d2](https://github.com/davidski/retirement-flywheel/commit/a0e89d22cb60dc2a6037feeae6979fcf7c3e996f))
* **app:** keep results tabs, chart picker, and baseline toggle in place on reload ([e8908b5](https://github.com/davidski/retirement-flywheel/commit/e8908b58a51fac9ebd46caf13c9ff662742107c8))
* **app:** let Setup notes and checkbox hints use the full note width ([fe61501](https://github.com/davidski/retirement-flywheel/commit/fe61501e148a48b86f6edfedf15e811ab803d391))
* **app:** let the adjustment notes wrap at page width, not table width ([4e655c5](https://github.com/davidski/retirement-flywheel/commit/4e655c5e01591b0a676805b3e42c27646a0a1557))
* **app:** put the inherited IRA Include box beside its title, as on cash events ([fcbc35e](https://github.com/davidski/retirement-flywheel/commit/fcbc35e467df528163974a91991e06ca5be9ce4e))
* **app:** show the inherited IRA first RMD age only under the stretch rule ([3bedfc5](https://github.com/davidski/retirement-flywheel/commit/3bedfc574e896a89ab5cf0ed44f65adc94ddf9e6))
* **app:** split the Results headline into two sentences ([96b0777](https://github.com/davidski/retirement-flywheel/commit/96b077760edbaa8e64c0013163a04470c3a2846e))
* **compare:** give the parity baseline an ending present value ([854181f](https://github.com/davidski/retirement-flywheel/commit/854181f59efbe2b151a0c1cb8af3b0b1f9e216d8))
* **compare:** show the break-even age row as plain text like the other rows ([eef8f71](https://github.com/davidski/retirement-flywheel/commit/eef8f7102f40f07242fb0a9d0099a0e1a8a12d4c))
* **engine:** cap an account's loss at its balance before earnings ([08ecc8b](https://github.com/davidski/retirement-flywheel/commit/08ecc8bf33c623ef0e563ba098eb664c36b7de99))
* **form:** treat a blank discount rate as zero ([05eb4ed](https://github.com/davidski/retirement-flywheel/commit/05eb4ed208b805cdf38580d9bf81e826556c1223))
* **import:** follow the selected set's spousal setting, flag a missing QCD source whatever D249 says ([5a457e1](https://github.com/davidski/retirement-flywheel/commit/5a457e116d99a165e301b32d62c34d0b3df42bbb))
* **import:** keep the primary spousal setting when the alternative set is empty ([3f8429b](https://github.com/davidski/retirement-flywheel/commit/3f8429b15c64168c8bc68151fbfb2f1253ad4764))
* **library:** drop the save note from the welcome screen ([505b9b4](https://github.com/davidski/retirement-flywheel/commit/505b9b4ca7d445f091bf97bcb4fea5d73739f98d))
* **results:** call the break-even chart value of conversions ([dddc574](https://github.com/davidski/retirement-flywheel/commit/dddc57484f75c2552fb447409b678f98387b4286))
* **setup:** label the prior-year MAGI boxes with their years ([f3cb0a9](https://github.com/davidski/retirement-flywheel/commit/f3cb0a968327e55f82070382ab7c48a35ab2c905))
* **strip:** name a deceased person in the break-even age and say what parity changes in the strip lead ([602bb05](https://github.com/davidski/retirement-flywheel/commit/602bb05fb10bf66bb5982a32a48bf929d53b7279))
* **strip:** one present-value factor for the net, younger heirs per year, break-even on Compare for any people ([734f63e](https://github.com/davidski/retirement-flywheel/commit/734f63ee895beabd6cd27ba73911608807ae6b0d))
* **strip:** use ⓘ for the caution line and align warning icons ([883d08e](https://github.com/davidski/retirement-flywheel/commit/883d08e7911e5beba3b0bf180facc9cffacfb633))
* **sweep:** drop after-tax income as a test-target measure ([71888a2](https://github.com/davidski/retirement-flywheel/commit/71888a270024829345d3932f7737e2fdd1f9c5a9))
* **sweep:** rank by ending less heirs' tax by default and drop ending portfolio ([06b5711](https://github.com/davidski/retirement-flywheel/commit/06b5711d86785780d098819a65703e537060a325))
* **ui:** name the IRMAA surcharges setting instead of "the Medicare model" ([6ef555c](https://github.com/davidski/retirement-flywheel/commit/6ef555cab4cf54a13e4bf96982940f271c058291))
* **web:** make Save a no-op when nothing changed ([4f6ee49](https://github.com/davidski/retirement-flywheel/commit/4f6ee490a818112e567c72a06b29c73b359e9553))
* **web:** read request bodies into a bytearray to avoid quadratic copying ([9587e86](https://github.com/davidski/retirement-flywheel/commit/9587e868394a5a20d82ae7c078bb10a54ccea1ab))


### Performance Improvements

* **app:** open Test targets at once and run the sweep after the page loads ([b0f41f9](https://github.com/davidski/retirement-flywheel/commit/b0f41f910d8b60c4c977bb1aa9e4da04b8802ad8))


### Documentation

* **app:** drop the ACA note's IRMAA aside ([62974d4](https://github.com/davidski/retirement-flywheel/commit/62974d42dccb3e6f9221f926424b2e8080f09d05))
* **app:** explain each one-off adjustment under its own table heading ([261b85f](https://github.com/davidski/retirement-flywheel/commit/261b85ffa3b4323335ea98d917e005ff1102b968))
* **app:** explain the heirs' RMD divisor on the setup page ([f768a3e](https://github.com/davidski/retirement-flywheel/commit/f768a3e47804cb69e28bc32c0e6d185cbe85b399))
* **app:** note the one-year heirs' tax estimate under parity in Sources and compatibility ([68c0a7f](https://github.com/davidski/retirement-flywheel/commit/68c0a7fc7861d0156e2999944927f7519701ba9e))
* **app:** say where ACA premiums go when not paid as an expense ([61f3d3b](https://github.com/davidski/retirement-flywheel/commit/61f3d3b29a283eb5265f698cfd3b8b6fc26b4689))
* **parameters:** mark the alternative SS set and QCDs as imported ([e05d144](https://github.com/davidski/retirement-flywheel/commit/e05d14440fe6a70b494270efa662038946a8390e))
* refresh README screenshots for 0.6.0 ([1116ce4](https://github.com/davidski/retirement-flywheel/commit/1116ce41569d7437460801eebc403a2ca43855d6))
* refresh README screenshots for the new strip and Results headline ([9dc5ebd](https://github.com/davidski/retirement-flywheel/commit/9dc5ebdb322a232547fff3d618ba4f3505d0404e))
* **results:** clarify the value of conversions note ([2a9bd30](https://github.com/davidski/retirement-flywheel/commit/2a9bd30325a73f6594979fe7b94fba7084b3f667))
* use named flags for validate-pe in the README ([ed5f887](https://github.com/davidski/retirement-flywheel/commit/ed5f887667dd1c97e20aee92710295ca1079fa57))

## [0.5.0](https://github.com/davidski/retirement-flywheel/compare/v0.4.0...v0.5.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* **engine:** a scenario that omits federal_index, ss[].cola or states[].escalation now uses the plan's inflation instead of 0, and one that omits states[].flat_base taxes state AGI instead of state taxable income. Set 0 or "taxable" explicitly for the old behavior.
* **engine,app:** drop the Social Security baseline claiming override

### Features

* **app:** add an account mix chart and make the bracket marks visible over the bar fill ([9f7bbdf](https://github.com/davidski/retirement-flywheel/commit/9f7bbdf3e8e96aed35c0faa23af5780565a9ea60))
* **app:** add hover tip text to the Test targets bars and the Cash flow arrows and boxes ([ae181de](https://github.com/davidski/retirement-flywheel/commit/ae181decd37626a8119179fd90ab88823471cb12))
* **app:** always show both Social Security sets and label the one the plan uses ([2408120](https://github.com/davidski/retirement-flywheel/commit/2408120619854dd002a7539b3e4a2cb79e97377b))
* **app:** cap Setup width so group rules end with its tables ([0874f5b](https://github.com/davidski/retirement-flywheel/commit/0874f5bef367b0361c30ad6240c04a088e238f25))
* **app:** copy or save charts as PNG or SVG ([0eb0266](https://github.com/davidski/retirement-flywheel/commit/0eb0266a31d0654a40c0ddc96fc2eb328baf4e37))
* **app:** enter Social Security PIA and current benefit per month, add set copy buttons ([42fe7c6](https://github.com/davidski/retirement-flywheel/commit/42fe7c6d508bf4cec353402559aee46752350a36))
* **app:** group the RPM import report by not imported, changed and check ([3ba2261](https://github.com/davidski/retirement-flywheel/commit/3ba22616397195ccbb7b909b9376f0816b20f720))
* **app:** grow cash events with Add event and tidy Setup layouts ([e0f99cf](https://github.com/davidski/retirement-flywheel/commit/e0f99cf8c1ab8c8fd3b8ee5df5e42de9f2281d5a))
* **app:** load the chosen year on change in Cash flow and Year detail ([999fc11](https://github.com/davidski/retirement-flywheel/commit/999fc114a02df77f786c0a41f88b0b5be6cd173e))
* **app:** move assumptions into a disclosure under the headline ([bd2ac77](https://github.com/davidski/retirement-flywheel/commit/bd2ac77fe57477821ad18e4e031574728a5a395a))
* **app:** put the year detail prev/next links after the picker ([fcfeac1](https://github.com/davidski/retirement-flywheel/commit/fcfeac1202c0e3051bd96a27eda00b733a2df83a))
* **app:** rename Conversion sweep tab to Test targets and move it next to Roth conversions ([b747864](https://github.com/davidski/retirement-flywheel/commit/b7478642c145282d012fe75f756dc50f3c8d93f4))
* **app:** show each year's values in a tooltip when hovering a chart ([c0ac5f9](https://github.com/davidski/retirement-flywheel/commit/c0ac5f9ef573934465155258636b0b8613328492))
* **app:** widen side gutters on screens 1800px and wider ([9371a61](https://github.com/davidski/retirement-flywheel/commit/9371a6155ac93058dafd39d0e92a8c7b8e5aa8e7))
* **engine,app:** drop the Social Security baseline claiming override ([0000bb9](https://github.com/davidski/retirement-flywheel/commit/0000bb9b0821c031c86f8b2340585d0b7ea74e9b))


### Bug Fixes

* **app:** annotate rpm.read flags as Flag ([3a0ca1d](https://github.com/davidski/retirement-flywheel/commit/3a0ca1df380d349c7d3ec3f7033ebeffb1d282d3))
* **app:** clarify the living expenses note ([2329520](https://github.com/davidski/retirement-flywheel/commit/232952065353156eab57d0ca9f6b25180d1d66c5))
* **app:** compare scenarios with different people counts and render unexpected errors as the error page ([7bd49aa](https://github.com/davidski/retirement-flywheel/commit/7bd49aa363e9422cdf8d241d7e8cdd1641e4eaab))
* **app:** draw bracket marks above and below the conversion bar, off the fills ([5d3ceaf](https://github.com/davidski/retirement-flywheel/commit/5d3ceaf2f2b9e2ffa2899c4c3a221f3c86597926))
* **app:** flag inherited IRA withdrawals apart from base-case adjustments on import ([cee6351](https://github.com/davidski/retirement-flywheel/commit/cee63518da6b033b46ebaa9a4a22ce47199d2fe9))
* **app:** give the Test targets intro a reading width and bottom margin ([968ec21](https://github.com/davidski/retirement-flywheel/commit/968ec2112318ed12bab7eeba7cc3bc5068f3d722))
* **app:** import spouse-inherited IRAs as the spouse's and automatic spousal benefits ([65227ed](https://github.com/davidski/retirement-flywheel/commit/65227ed139b27c1c89b35b74d82017b505fdb6ca))
* **app:** keep a keyboard-opened chart tip when focus scrolls the page ([f3314b9](https://github.com/davidski/retirement-flywheel/commit/f3314b9787d0afd547213a97b32359f6cd894298))
* **app:** keep a stored yearly Social Security amount exact when the form opens it ([c35a867](https://github.com/davidski/retirement-flywheel/commit/c35a867570977eb093b34500a5f36d2eec8fadfd))
* **app:** keep Use in plan buttons one size and clarify the test targets notes ([3c6223b](https://github.com/davidski/retirement-flywheel/commit/3c6223be8d91e047b61a9b31956834765935dc41))
* **app:** make chart year cells keyboard-reachable and named ([2760b79](https://github.com/davidski/retirement-flywheel/commit/2760b799dd4f5ef9dd2cb1e157a46f00cad1a5c3))
* **app:** name what a blank field does in Setup placeholders ([45e04f3](https://github.com/davidski/retirement-flywheel/commit/45e04f3295f0f84e482233a9fa75cae09cc80889))
* **app:** one roving tab stop per chart, named cells, tooltip kept on screen ([d963dbf](https://github.com/davidski/retirement-flywheel/commit/d963dbfa387be3d1ac8cae1e1ee19d8fd678e7ae))
* **app:** reserve bold width in the chart picker and column tabs ([c24a0de](https://github.com/davidski/retirement-flywheel/commit/c24a0de07677cda479364d31b9e0de967665cba8))
* **app:** shorten conversion dropdown labels to fit ([46b5845](https://github.com/davidski/retirement-flywheel/commit/46b5845d1f9510a11abab31364c21ffd939150f7))
* **app:** skip error slots for hidden yearly SS fields and match SPEC wording ([997b67d](https://github.com/davidski/retirement-flywheel/commit/997b67d1a91f98b3a6d41e9197384d9271fdd383))
* **app:** unpin the tab bar at 48em so it never wraps while sticky ([0d15d96](https://github.com/davidski/retirement-flywheel/commit/0d15d960264822a923e68d9b5020561dcc91f7da))
* **app:** unpin the tab bar at 50em to allow for a scrollbar, and note No conversions in the intro ([78be0a0](https://github.com/davidski/retirement-flywheel/commit/78be0a089e861f592b6abd6ed03aea6d491345c7))
* **engine:** unset COLA, indexing and escalation follow inflation; flat state base defaults to AGI ([f51acf1](https://github.com/davidski/retirement-flywheel/commit/f51acf14f023fd9d1a87dc4265331c553adb4810))


### Documentation

* add a reference to every engine scenario parameter ([4aac966](https://github.com/davidski/retirement-flywheel/commit/4aac96650c7f05d46d3402060ad6326dae4d1456))
* describe the exact yearly amount kept beside the monthly input ([ec51970](https://github.com/davidski/retirement-flywheel/commit/ec51970fde3f62add3e418f13c28e9c2f9d875c5))
* match the parameter reference to the inherited IRA and spousal import ([780cdfe](https://github.com/davidski/retirement-flywheel/commit/780cdfe0270d1b01f78e5dea8975685b5755faf9))
* match the parameter reference to the new engine defaults ([ef12100](https://github.com/davidski/retirement-flywheel/commit/ef1210015221e3693c969b8d70dc57da49a72e91))
* note that unsaved changes are shared and lost on restart ([63749e1](https://github.com/davidski/retirement-flywheel/commit/63749e1a6e50de7a1ca299244371007c21b8d488))
* refresh the README Results screenshot for the assumptions disclosure and Account mix chart ([56175b1](https://github.com/davidski/retirement-flywheel/commit/56175b14cdd7cb5d06380ae6e2ec9e0583b2a531))
* refresh the README screenshots for the Test targets tab and current Setup layout ([e20f223](https://github.com/davidski/retirement-flywheel/commit/e20f223e8668030d566d14fcb7a161a579cbe935))
* refresh the README Setup screenshot for the narrower Setup column ([35be89e](https://github.com/davidski/retirement-flywheel/commit/35be89ed2bd21db0d094f520c599e71656a1953e))
* **research:** drop SPEC draft numbers and note reference copy reverification ([9038a13](https://github.com/davidski/retirement-flywheel/commit/9038a13347e731247421d35ba859bf46bb168caf))
* say default 0, not blank, for prior MAGIs and the taxable minimum ([372dc87](https://github.com/davidski/retirement-flywheel/commit/372dc8733c7410822b04ba0336d0e416baf5ae9b))
* **spec:** say whose age each schedule uses ([424bab6](https://github.com/davidski/retirement-flywheel/commit/424bab634ea1bb507a20170c63db94983c69b73f))
* tighten README intro and move rounding tip to getting started ([12b40bf](https://github.com/davidski/retirement-flywheel/commit/12b40bf52960aa28dace687a3776bbe5a54433b0))

## [0.4.0](https://github.com/davidski/retirement-flywheel/compare/v0.3.0...v0.4.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* imports change from engine/app to flywheel.engine/flywheel.app.

### Features

* **app:** flag cash shortfalls and running out of money in the summary strip ([e0224e7](https://github.com/davidski/retirement-flywheel/commit/e0224e7056b075a48eee9cc9850f8ae08e57ba2b))
* **app:** merge the plan and baseline cash lines when they match ([af9eb41](https://github.com/davidski/retirement-flywheel/commit/af9eb419e22726be4d5ebbac5e471de000855533))
* **engine,app:** add an include switch for each cash event ([1a95617](https://github.com/davidski/retirement-flywheel/commit/1a9561756ddc79129d4dc9f1b3f055c3ad8a7fb4))
* **engine,app:** add an include switch for each inherited IRA ([330aa7a](https://github.com/davidski/retirement-flywheel/commit/330aa7af63b15b26c0fa456f5ec8eeaf0de53d40))
* **engine,app:** add an include switch for each QCD stream ([2156c28](https://github.com/davidski/retirement-flywheel/commit/2156c287fba0bb5d0ddce4aadf90a358d6f3bdec))
* **setup:** give the taxable account, IRAs, and withdrawals their own headings ([1ffb4ed](https://github.com/davidski/retirement-flywheel/commit/1ffb4edeeb89e6e46596782fd42b05654fd33fea))
* **setup:** group withdrawal settings, flatten Money in, show discount rate ([18ed06c](https://github.com/davidski/retirement-flywheel/commit/18ed06c929a764f12688f5f31ca9e6f923992e17))
* **setup:** lay out Taxes as federal, a per-state table, and tax law ([9eb5898](https://github.com/davidski/retirement-flywheel/commit/9eb5898d3c37a6a5e7d68efb2360e83943e79a4b))
* **setup:** order What you own as holdings, growth, contributions, withdrawals ([fd75dca](https://github.com/davidski/retirement-flywheel/commit/fd75dca0fdca7f80b6c2c19ca11afe5922ae9946))
* **setup:** regroup Setup into six groups ([9f647df](https://github.com/davidski/retirement-flywheel/commit/9f647dfb716b08105d81192aa53913288b8d6be2))
* **setup:** show Alternate only when used, move rounding, label state copies ([d1ddd2a](https://github.com/davidski/retirement-flywheel/commit/d1ddd2ae9d25da131ef23527fc3355efe5482783))


### Bug Fixes

* **app:** give the QCD Include box an error slot and the event Include box its own row ([e3b3ede](https://github.com/davidski/retirement-flywheel/commit/e3b3edeefd0426a2155caea2844f780d4a8996d0))
* **app:** show the first cash shortfall, year runs, and quiet strip lines ([9e48a83](https://github.com/davidski/retirement-flywheel/commit/9e48a83d09ffb29f01a377c0509d44b8a5790579))
* **docker:** send the flywheel package to the build context ([9c72c26](https://github.com/davidski/retirement-flywheel/commit/9c72c26b86b7e8da09dab7b73f34d1901ec14698))
* **engine,app:** refuse an off IRA's baseline adjustment, keep empty-slot messages ([b525693](https://github.com/davidski/retirement-flywheel/commit/b525693b1d9283f14959435190361b306840debb))
* **engine,app:** refuse switched-off conversion targets and SPIA funding, check off slots ([1d56caa](https://github.com/davidski/retirement-flywheel/commit/1d56caa488b6872e2a9fee97f553f8a61373b14f))
* **engine:** index the joint standard deduction as twice single; keep M6 comparison exact ([9801081](https://github.com/davidski/retirement-flywheel/commit/9801081f0d308f0e012f46100ea03b8cf8bb08ab))
* **engine:** name the broken rule instead of dumping the whole scenario ([#88](https://github.com/davidski/retirement-flywheel/issues/88)) ([f77c3e7](https://github.com/davidski/retirement-flywheel/commit/f77c3e71022f7d6fe6a652ad4315a5ac0dcfe927))
* **engine:** stop reproducing RPM calculation and law errors under parity ([ec29b07](https://github.com/davidski/retirement-flywheel/commit/ec29b077af6f031726b068c5b742623b0b29a01e))
* **import:** hold only stretch inheritances at the current age from the start ([dee4459](https://github.com/davidski/retirement-flywheel/commit/dee445902b0f773946a73cbefac5a92b13abf092))
* **setup:** rename Taxable minimum to Minimum taxable balance ([da16119](https://github.com/davidski/retirement-flywheel/commit/da16119ecf90cad11a346da4c677f7e0f7208042))
* **web:** refuse to save over a scenario file changed on disk ([#87](https://github.com/davidski/retirement-flywheel/issues/87)) ([c136e61](https://github.com/davidski/retirement-flywheel/commit/c136e61e4507ae32278811dcf0ee6992bd0d07b0))


### Documentation

* **readme:** point to the renamed 13b anchor ([007bda9](https://github.com/davidski/retirement-flywheel/commit/007bda918df925fa29870855b9059f4df54ca0e8))
* **spec:** apply technical-writing review to sections 2, 12, and 13 ([f59fa09](https://github.com/davidski/retirement-flywheel/commit/f59fa093309fa563be3f809bf5ab3a6d71a7dbc7))
* **spec:** drop per-entry former-ID tags from 13b ([70be298](https://github.com/davidski/retirement-flywheel/commit/70be298cf5721d0cafd4fa6d1e20d73bcb397890))
* **spec:** explain how the golden comparison re-applies RPM's behavior ([7a2a0e4](https://github.com/davidski/retirement-flywheel/commit/7a2a0e40692b9d0c0178265550935820c11bdc60))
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


## [0.2.0](https://github.com/davidski/retirement-flywheel/compare/v0.1.0...v0.2.0) (2026-12-30)


### Features

* add headless flywheel run and an agent skill to read its results ([#49](https://github.com/davidski/retirement-flywheel/issues/49)) ([185fae8](https://github.com/davidski/retirement-flywheel/commit/185fae8c255416007515617840cacf4dc89bd7de))
* **compare:** compare scenarios over the years they share ([#48](https://github.com/davidski/retirement-flywheel/issues/48)) ([f975cc0](https://github.com/davidski/retirement-flywheel/commit/f975cc0d7c593e15a77157edfb55326853c9f878))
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
