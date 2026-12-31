# Changelog

## [0.5.0](https://github.com/davidski/retirement-flywheel/compare/v0.4.0...v0.5.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* **engine:** a scenario that omits federal_index, ss[].cola or states[].escalation now uses the plan's inflation instead of 0, and one that omits states[].flat_base taxes state AGI instead of state taxable income. Set 0 or "taxable" explicitly for the old behavior.
* **engine,app:** drop the Social Security baseline claiming override

### Features

* **app:** add an account mix chart and clearer bracket marks ([428ae3e](https://github.com/davidski/retirement-flywheel/commit/428ae3e44913aa6c35d941e355f1d957dc2043c2))
* **app:** add an account mix chart and make the bracket marks visible over the bar fill ([9f7bbdf](https://github.com/davidski/retirement-flywheel/commit/9f7bbdf3e8e96aed35c0faa23af5780565a9ea60))
* **app:** add hover tip text to the Test targets bars and the Cash flow arrows and boxes ([ae181de](https://github.com/davidski/retirement-flywheel/commit/ae181decd37626a8119179fd90ab88823471cb12))
* **app:** always show both Social Security sets and label the one the plan uses ([2cd5ebb](https://github.com/davidski/retirement-flywheel/commit/2cd5ebb41b594a4522750559fcb66ae932e230c6))
* **app:** always show both Social Security sets and label the one the plan uses ([2408120](https://github.com/davidski/retirement-flywheel/commit/2408120619854dd002a7539b3e4a2cb79e97377b))
* **app:** cap Setup width so group rules end with its tables ([0874f5b](https://github.com/davidski/retirement-flywheel/commit/0874f5bef367b0361c30ad6240c04a088e238f25))
* **app:** copy or save charts as PNG or SVG ([114cebe](https://github.com/davidski/retirement-flywheel/commit/114cebe27a38fd4201c880bbd614876ac45e6d67))
* **app:** copy or save charts as PNG or SVG ([0eb0266](https://github.com/davidski/retirement-flywheel/commit/0eb0266a31d0654a40c0ddc96fc2eb328baf4e37))
* **app:** enter Social Security PIA and current benefit per month, add set copy buttons ([42fe7c6](https://github.com/davidski/retirement-flywheel/commit/42fe7c6d508bf4cec353402559aee46752350a36))
* **app:** group the RPM import report by not imported, changed and check ([04a60d1](https://github.com/davidski/retirement-flywheel/commit/04a60d193ce8ca5a69cab165ceac3d691e8f639a))
* **app:** group the RPM import report by not imported, changed and check ([3ba2261](https://github.com/davidski/retirement-flywheel/commit/3ba22616397195ccbb7b909b9376f0816b20f720))
* **app:** grow cash events with Add event and tidy Setup layouts ([839c65c](https://github.com/davidski/retirement-flywheel/commit/839c65c1abff838f6df95f114f3eff00ccb90333))
* **app:** grow cash events with Add event and tidy Setup layouts ([e0f99cf](https://github.com/davidski/retirement-flywheel/commit/e0f99cf8c1ab8c8fd3b8ee5df5e42de9f2281d5a))
* **app:** hover tooltips on every chart ([8b46ee9](https://github.com/davidski/retirement-flywheel/commit/8b46ee951362704b05219359b38cec10e9c2c78a))
* **app:** load the chosen year on change in Cash flow and Year detail ([bd75ffa](https://github.com/davidski/retirement-flywheel/commit/bd75ffacefc782823dc15ba9328a6b0a8960fcf9))
* **app:** load the chosen year on change in Cash flow and Year detail ([999fc11](https://github.com/davidski/retirement-flywheel/commit/999fc114a02df77f786c0a41f88b0b5be6cd173e))
* **app:** monthly Social Security entry and set copy buttons ([31776db](https://github.com/davidski/retirement-flywheel/commit/31776db518829dfc15d9123a798675149ba1453d))
* **app:** move assumptions into a disclosure under the headline ([dbbf1f1](https://github.com/davidski/retirement-flywheel/commit/dbbf1f1b8375093f04ad16b982b9c9083d5bc125))
* **app:** move assumptions into a disclosure under the headline ([bd2ac77](https://github.com/davidski/retirement-flywheel/commit/bd2ac77fe57477821ad18e4e031574728a5a395a))
* **app:** put the year detail prev/next links after the picker ([1d74409](https://github.com/davidski/retirement-flywheel/commit/1d74409763dfee9b250d3a5f0d708856ede7d2cb))
* **app:** put the year detail prev/next links after the picker ([fcfeac1](https://github.com/davidski/retirement-flywheel/commit/fcfeac1202c0e3051bd96a27eda00b733a2df83a))
* **app:** rename Conversion sweep tab to Test targets and move it next to Roth conversions ([b747864](https://github.com/davidski/retirement-flywheel/commit/b7478642c145282d012fe75f756dc50f3c8d93f4))
* **app:** rename Conversion sweep to Test targets and move it next to Roth conversions ([591af1b](https://github.com/davidski/retirement-flywheel/commit/591af1b377bf5fa373e06ad2caf3e9f5cc48f4a1))
* **app:** show each year's values in a tooltip when hovering a chart ([c0ac5f9](https://github.com/davidski/retirement-flywheel/commit/c0ac5f9ef573934465155258636b0b8613328492))
* **app:** widen side gutters on screens 1800px and wider ([9371a61](https://github.com/davidski/retirement-flywheel/commit/9371a6155ac93058dafd39d0e92a8c7b8e5aa8e7))
* **app:** wider gutters on wide screens and a narrower Setup column ([2deafb0](https://github.com/davidski/retirement-flywheel/commit/2deafb0f79584fc60964f85a0866aca092ab41de))
* **engine,app:** drop the Social Security baseline claiming override ([0000bb9](https://github.com/davidski/retirement-flywheel/commit/0000bb9b0821c031c86f8b2340585d0b7ea74e9b))


### Bug Fixes

* **app:** annotate rpm.read flags as Flag ([3a0ca1d](https://github.com/davidski/retirement-flywheel/commit/3a0ca1df380d349c7d3ec3f7033ebeffb1d282d3))
* **app:** clarify the living expenses note ([e6986e1](https://github.com/davidski/retirement-flywheel/commit/e6986e13038a1a56b41661596e8d525f9449d40e))
* **app:** clarify the living expenses note ([2329520](https://github.com/davidski/retirement-flywheel/commit/232952065353156eab57d0ca9f6b25180d1d66c5))
* **app:** compare scenarios with different people counts and render unexpected errors as the error page ([6ef704b](https://github.com/davidski/retirement-flywheel/commit/6ef704bb5339e52f5b6749aef63fd1d68d8b7a92))
* **app:** compare scenarios with different people counts and render unexpected errors as the error page ([7bd49aa](https://github.com/davidski/retirement-flywheel/commit/7bd49aa363e9422cdf8d241d7e8cdd1641e4eaab))
* **app:** draw bracket marks above and below the conversion bar, off the fills ([5d3ceaf](https://github.com/davidski/retirement-flywheel/commit/5d3ceaf2f2b9e2ffa2899c4c3a221f3c86597926))
* **app:** flag inherited IRA withdrawals apart from base-case adjustments on import ([09d3024](https://github.com/davidski/retirement-flywheel/commit/09d3024911ebcac82380b8397d4ac74daeae4ecd))
* **app:** flag inherited IRA withdrawals apart from base-case adjustments on import ([cee6351](https://github.com/davidski/retirement-flywheel/commit/cee63518da6b033b46ebaa9a4a22ce47199d2fe9))
* **app:** give the Test targets intro a reading width and bottom margin ([4152ce9](https://github.com/davidski/retirement-flywheel/commit/4152ce9ba5ee3c27c0fd73f6dd30da6e47fcaea1))
* **app:** give the Test targets intro a reading width and bottom margin ([968ec21](https://github.com/davidski/retirement-flywheel/commit/968ec2112318ed12bab7eeba7cc3bc5068f3d722))
* **app:** import spouse-inherited IRAs as the spouse's and automatic spousal benefits ([d0e057b](https://github.com/davidski/retirement-flywheel/commit/d0e057b8d1ba9e31b2c08ad2af14f1d08d1d4c5c))
* **app:** import spouse-inherited IRAs as the spouse's and automatic spousal benefits ([65227ed](https://github.com/davidski/retirement-flywheel/commit/65227ed139b27c1c89b35b74d82017b505fdb6ca))
* **app:** keep a keyboard-opened chart tip when focus scrolls the page ([f3314b9](https://github.com/davidski/retirement-flywheel/commit/f3314b9787d0afd547213a97b32359f6cd894298))
* **app:** keep a stored yearly Social Security amount exact when the form opens it ([c35a867](https://github.com/davidski/retirement-flywheel/commit/c35a867570977eb093b34500a5f36d2eec8fadfd))
* **app:** keep Use in plan buttons one size and clarify the test targets notes ([4c895f1](https://github.com/davidski/retirement-flywheel/commit/4c895f10d3aed8fd70480b789affdf0913755a6a))
* **app:** keep Use in plan buttons one size and clarify the test targets notes ([3c6223b](https://github.com/davidski/retirement-flywheel/commit/3c6223be8d91e047b61a9b31956834765935dc41))
* **app:** make chart year cells keyboard-reachable and named ([2760b79](https://github.com/davidski/retirement-flywheel/commit/2760b799dd4f5ef9dd2cb1e157a46f00cad1a5c3))
* **app:** name what a blank field does in Setup placeholders ([d57dac2](https://github.com/davidski/retirement-flywheel/commit/d57dac2db4bc4fa47b3ae477957a6754c95a70ff))
* **app:** name what a blank field does in Setup placeholders ([45e04f3](https://github.com/davidski/retirement-flywheel/commit/45e04f3295f0f84e482233a9fa75cae09cc80889))
* **app:** one roving tab stop per chart, named cells, tooltip kept on screen ([d963dbf](https://github.com/davidski/retirement-flywheel/commit/d963dbfa387be3d1ac8cae1e1ee19d8fd678e7ae))
* **app:** reserve bold width in the chart picker and column tabs ([aa2cf5a](https://github.com/davidski/retirement-flywheel/commit/aa2cf5a5b313a0efece211face5e1476276e2427))
* **app:** reserve bold width in the chart picker and column tabs ([c24a0de](https://github.com/davidski/retirement-flywheel/commit/c24a0de07677cda479364d31b9e0de967665cba8))
* **app:** shorten conversion dropdown labels to fit ([e982ff1](https://github.com/davidski/retirement-flywheel/commit/e982ff105f849817dc4acc790f98d9f7db22a2e8))
* **app:** shorten conversion dropdown labels to fit ([46b5845](https://github.com/davidski/retirement-flywheel/commit/46b5845d1f9510a11abab31364c21ffd939150f7))
* **app:** skip error slots for hidden yearly SS fields and match SPEC wording ([997b67d](https://github.com/davidski/retirement-flywheel/commit/997b67d1a91f98b3a6d41e9197384d9271fdd383))
* **app:** unpin the tab bar at 48em so it never wraps while sticky ([0d15d96](https://github.com/davidski/retirement-flywheel/commit/0d15d960264822a923e68d9b5020561dcc91f7da))
* **app:** unpin the tab bar at 50em to allow for a scrollbar, and note No conversions in the intro ([78be0a0](https://github.com/davidski/retirement-flywheel/commit/78be0a089e861f592b6abd6ed03aea6d491345c7))
* **engine:** unset COLA, indexing and escalation follow inflation; flat state base defaults to AGI ([f51acf1](https://github.com/davidski/retirement-flywheel/commit/f51acf14f023fd9d1a87dc4265331c553adb4810))


### Documentation

* add a reference to every engine scenario parameter ([24a6aa0](https://github.com/davidski/retirement-flywheel/commit/24a6aa0b335a13603ece3724c87be8125488c8e5))
* add a reference to every engine scenario parameter ([4aac966](https://github.com/davidski/retirement-flywheel/commit/4aac96650c7f05d46d3402060ad6326dae4d1456))
* describe the exact yearly amount kept beside the monthly input ([ec51970](https://github.com/davidski/retirement-flywheel/commit/ec51970fde3f62add3e418f13c28e9c2f9d875c5))
* match the parameter reference to the inherited IRA and spousal import ([780cdfe](https://github.com/davidski/retirement-flywheel/commit/780cdfe0270d1b01f78e5dea8975685b5755faf9))
* match the parameter reference to the new engine defaults ([ef12100](https://github.com/davidski/retirement-flywheel/commit/ef1210015221e3693c969b8d70dc57da49a72e91))
* note that unsaved changes are shared and lost on restart ([1165bbc](https://github.com/davidski/retirement-flywheel/commit/1165bbcf74cebfb9e3afce5ec0be6f057c81f75b))
* note that unsaved changes are shared and lost on restart ([63749e1](https://github.com/davidski/retirement-flywheel/commit/63749e1a6e50de7a1ca299244371007c21b8d488))
* refresh the README Results screenshot for 0.5.0 ([c330866](https://github.com/davidski/retirement-flywheel/commit/c330866f178d305f2df7bf3022c0ec4925cb5222))
* refresh the README Results screenshot for the assumptions disclosure and Account mix chart ([56175b1](https://github.com/davidski/retirement-flywheel/commit/56175b14cdd7cb5d06380ae6e2ec9e0583b2a531))
* refresh the README screenshots for the Test targets tab and current Setup layout ([e20f223](https://github.com/davidski/retirement-flywheel/commit/e20f223e8668030d566d14fcb7a161a579cbe935))
* refresh the README Setup screenshot for the narrower Setup column ([35be89e](https://github.com/davidski/retirement-flywheel/commit/35be89ed2bd21db0d094f520c599e71656a1953e))
* **research:** drop SPEC draft numbers and note reference copy reverification ([2789be4](https://github.com/davidski/retirement-flywheel/commit/2789be45328d7fc31851d6ecfe97905cb94e2e88))
* **research:** drop SPEC draft numbers and note reference copy reverification ([9038a13](https://github.com/davidski/retirement-flywheel/commit/9038a13347e731247421d35ba859bf46bb168caf))
* say default 0, not blank, for prior MAGIs and the taxable minimum ([b7d564b](https://github.com/davidski/retirement-flywheel/commit/b7d564b95506c42e539feb0eb0ddca1aa7b46c71))
* say default 0, not blank, for prior MAGIs and the taxable minimum ([372dc87](https://github.com/davidski/retirement-flywheel/commit/372dc8733c7410822b04ba0336d0e416baf5ae9b))
* **spec:** say whose age each schedule uses ([f9cc309](https://github.com/davidski/retirement-flywheel/commit/f9cc30938433eda9c222c8901be1707b7863c2d4))
* **spec:** say whose age each schedule uses ([424bab6](https://github.com/davidski/retirement-flywheel/commit/424bab634ea1bb507a20170c63db94983c69b73f))
* tighten README intro and move rounding tip to getting started ([6f0cb90](https://github.com/davidski/retirement-flywheel/commit/6f0cb9022638812587f00018d1f55a429d5bbe41))
* tighten README intro and move rounding tip to getting started ([12b40bf](https://github.com/davidski/retirement-flywheel/commit/12b40bf52960aa28dace687a3776bbe5a54433b0))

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
