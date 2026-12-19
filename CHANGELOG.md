# Changelog

## [2.2.0](https://github.com/the-hcma/domesti-bot/compare/domesti-bot-v2.1.2...domesti-bot-v2.2.0) (2026-12-19)


### Features

* add visitor mode to keep selected devices on ([#985](https://github.com/the-hcma/domesti-bot/issues/985)) ([2eb0710](https://github.com/the-hcma/domesti-bot/commit/2eb0710430e944e92454e0d46184537b4dc7c2f4))
* **web:** group Automations → Visitors devices by family ([#988](https://github.com/the-hcma/domesti-bot/issues/988)) ([0645b05](https://github.com/the-hcma/domesti-bot/commit/0645b05f3df5393d185aaeb0cab03f3bf77871dd))


### Bug Fixes

* **deps:** replace orjson with the patched meteorjson fork ([#1004](https://github.com/the-hcma/domesti-bot/issues/1004)) ([#1015](https://github.com/the-hcma/domesti-bot/issues/1015)) ([a0e5ced](https://github.com/the-hcma/domesti-bot/commit/a0e5cedab9479fa9ec8fc80fee76555d15fb414c))
* **ep1:** discover sensors when UDP 5353 is held by another program ([#1012](https://github.com/the-hcma/domesti-bot/issues/1012)) ([#1013](https://github.com/the-hcma/domesti-bot/issues/1013)) ([44252c6](https://github.com/the-hcma/domesti-bot/commit/44252c6052bc22edcfc2204385efcee0cb307daf))
* **rules:** align daytime basement arrival with morning schedules ([#996](https://github.com/the-hcma/domesti-bot/issues/996)) ([ebeb613](https://github.com/the-hcma/domesti-bot/commit/ebeb6134b0864ebd1642d5bcf9e5eaca68a4eb18))
* **time:** show local time with UTC in parentheses in human-facing timestamps ([#976](https://github.com/the-hcma/domesti-bot/issues/976)) ([22a0736](https://github.com/the-hcma/domesti-bot/commit/22a07367e1c9526b99d412ebb0656da05a2d08bc))
* **ui-state:** keep one unreadable Kasa device from failing the whole UI state ([#1010](https://github.com/the-hcma/domesti-bot/issues/1010)) ([#1011](https://github.com/the-hcma/domesti-bot/issues/1011)) ([a89a469](https://github.com/the-hcma/domesti-bot/commit/a89a46969f354cd1d60f15de310ee526645c4453))

## [2.1.2](https://github.com/the-hcma/domesti-bot/compare/domesti-bot-v2.1.1...domesti-bot-v2.1.2) (2026-11-24)


### Bug Fixes

* **rules:** ask the user whose stale track leaves togetherness unknown, the arriving user included ([#970](https://github.com/the-hcma/domesti-bot/issues/970)) ([#971](https://github.com/the-hcma/domesti-bot/issues/971)) ([e7a1e16](https://github.com/the-hcma/domesti-bot/commit/e7a1e16e3eb00af5de38e68c0710b246d393d02c))

## [2.1.1](https://github.com/the-hcma/domesti-bot/compare/domesti-bot-v2.1.0...domesti-bot-v2.1.1) (2026-11-23)


### Bug Fixes

* **rules:** a phone resident on the home Wi-Fi settles an arriving user's togetherness ([#966](https://github.com/the-hcma/domesti-bot/issues/966)) ([#967](https://github.com/the-hcma/domesti-bot/issues/967)) ([4ad0cf7](https://github.com/the-hcma/domesti-bot/commit/4ad0cf7ba8768772b5ac788b46fc0691b81f6da9))

## [2.1.0](https://github.com/the-hcma/domesti-bot/compare/domesti-bot-v2.0.0...domesti-bot-v2.1.0) (2026-11-22)


### Features

* add device_not_manually_off_within rule condition ([#835](https://github.com/the-hcma/domesti-bot/issues/835)) ([#836](https://github.com/the-hcma/domesti-bot/issues/836)) ([9da4c15](https://github.com/the-hcma/domesti-bot/commit/9da4c15474f41b1db9e6e69bc76e8761d675559e))
* add dry_run mode for rules that emails what they would do ([#840](https://github.com/the-hcma/domesti-bot/issues/840)) ([#841](https://github.com/the-hcma/domesti-bot/issues/841)) ([9b0f9e0](https://github.com/the-hcma/domesti-bot/commit/9b0f9e0842d41753122a4390097e26d103491f79))
* add max_inside_s window to users_inside_geofence_for_s and bound the garage alone rules ([#833](https://github.com/the-hcma/domesti-bot/issues/833)) ([#845](https://github.com/the-hcma/domesti-bot/issues/845)) ([cea9ee7](https://github.com/the-hcma/domesti-bot/commit/cea9ee7cd9c2a6370f1e38e8403c4a539de50a5d))
* add sample garage arrival rules that pick the door to open ([#833](https://github.com/the-hcma/domesti-bot/issues/833)) ([#844](https://github.com/the-hcma/domesti-bot/issues/844)) ([dd54a8e](https://github.com/the-hcma/domesti-bot/commit/dd54a8e34f361c0107eafed89335949f86e544dc))
* add users_arrived_together rule condition ([#834](https://github.com/the-hcma/domesti-bot/issues/834)) ([#842](https://github.com/the-hcma/domesti-bot/issues/842)) ([f1a1b02](https://github.com/the-hcma/domesti-bot/commit/f1a1b02ebae3ac214be712996a169e036a79293d))
* add users_together rule condition scored from interpolated tracks ([#856](https://github.com/the-hcma/domesti-bot/issues/856)) ([#858](https://github.com/the-hcma/domesti-bot/issues/858)) ([bca4373](https://github.com/the-hcma/domesti-bot/commit/bca43735404d0fdb560c55115b1f3a5b102a1bbf))
* defer geofence edges when togetherness is unknown ([#887](https://github.com/the-hcma/domesti-bot/issues/887)) ([412e3d6](https://github.com/the-hcma/domesti-bot/commit/412e3d621f2133082ba7acc0a6a2965c456765dd))
* email the reason when a rule is held off by a manual turn-off ([#838](https://github.com/the-hcma/domesti-bot/issues/838)) ([#839](https://github.com/the-hcma/domesti-bot/issues/839)) ([c6c907f](https://github.com/the-hcma/domesti-bot/commit/c6c907f3ffb5042213c8ac77e51e7466efdd9691))
* flag a Sonos speaker that stops answering and raise presence notices ([#876](https://github.com/the-hcma/domesti-bot/issues/876)) ([#884](https://github.com/the-hcma/domesti-bot/issues/884)) ([ebba50e](https://github.com/the-hcma/domesti-bot/commit/ebba50e272142ef50cadd0c96a53981d91ed568e))
* flag, recover and forget unresponsive EP1 sensors ([#876](https://github.com/the-hcma/domesti-bot/issues/876)) ([#893](https://github.com/the-hcma/domesti-bot/issues/893)) ([bfcc4e2](https://github.com/the-hcma/domesti-bot/commit/bfcc4e2510f8cc37ff61f4ba173a30e35ce28b69))
* include the togetherness facts in the rule fire email ([#865](https://github.com/the-hcma/domesti-bot/issues/865)) ([abcef31](https://github.com/the-hcma/domesti-bot/commit/abcef31edd4dd73f8495b90b04d9dd1111d413aa))
* log when users begin and stop travelling together ([#860](https://github.com/the-hcma/domesti-bot/issues/860)) ([#861](https://github.com/the-hcma/domesti-bot/issues/861)) ([928496d](https://github.com/the-hcma/domesti-bot/commit/928496d4f425ed588c5a77e32a297e80c4285536))
* persist last rule evaluation outcome in rule status ([#888](https://github.com/the-hcma/domesti-bot/issues/888)) ([a021a84](https://github.com/the-hcma/domesti-bot/commit/a021a843e001441a10d653d9c00b47cbe0e28c48))
* persist the keep-checking answer for missing devices across restarts ([#874](https://github.com/the-hcma/domesti-bot/issues/874)) ([#877](https://github.com/the-hcma/domesti-bot/issues/877)) ([1b46579](https://github.com/the-hcma/domesti-bot/commit/1b46579dd4eb8a901cb2f0572a8c255ffb2b344d))
* poll devices watched by turn-on rules every 5 s while their time window is open ([#854](https://github.com/the-hcma/domesti-bot/issues/854)) ([#855](https://github.com/the-hcma/domesti-bot/issues/855)) ([2709bcd](https://github.com/the-hcma/domesti-bot/commit/2709bcd6507c9b88ee3c0d5aae6c272a126d3353))
* raise device presence notices when a Kasa plug stops or resumes responding ([#867](https://github.com/the-hcma/domesti-bot/issues/867)) ([#870](https://github.com/the-hcma/domesti-bot/issues/870)) ([2c0b436](https://github.com/the-hcma/domesti-bot/commit/2c0b436c9c9d4472bca3247b540f902d29eab68d))
* reconnect unresponsive Kasa plugs on their own when they answer again ([#867](https://github.com/the-hcma/domesti-bot/issues/867)) ([#869](https://github.com/the-hcma/domesti-bot/issues/869)) ([8211bad](https://github.com/the-hcma/domesti-bot/commit/8211bad954056888fecdeea218508fe2911d3ba1))
* recover and forget unresponsive Sonos speakers ([#876](https://github.com/the-hcma/domesti-bot/issues/876)) ([#891](https://github.com/the-hcma/domesti-bot/issues/891)) ([c5033df](https://github.com/the-hcma/domesti-bot/commit/c5033df3811945c6c252f0c82dbcb2b720f86519))
* **rules:** add devices_any_transitioned_to_state edge condition ([#850](https://github.com/the-hcma/domesti-bot/issues/850)) ([0e4743e](https://github.com/the-hcma/domesti-bot/commit/0e4743ea06566aede1178ad0bec381e8a17071e1))
* **rules:** allow several time windows on device transition rules ([#851](https://github.com/the-hcma/domesti-bot/issues/851)) ([f0d0812](https://github.com/the-hcma/domesti-bot/commit/f0d0812d47c05ea25b6d86b48268befaf6982912))
* **rules:** take garage-entry samples live (drop dry-run) ([#949](https://github.com/the-hcma/domesti-bot/issues/949)) ([9a21649](https://github.com/the-hcma/domesti-bot/commit/9a21649334f205f208bd35f5ec911197d0bbc4ad))
* sample garage entry rules that open a door at the geofence crossing ([#856](https://github.com/the-hcma/domesti-bot/issues/856)) ([#862](https://github.com/the-hcma/domesti-bot/issues/862)) ([1caa263](https://github.com/the-hcma/domesti-bot/commit/1caa263e1f45d91806761968d5aaff19dd98fca3))
* score whether two users travel together from interpolated tracks ([#856](https://github.com/the-hcma/domesti-bot/issues/856)) ([#857](https://github.com/the-hcma/domesti-bot/issues/857)) ([e2eeead](https://github.com/the-hcma/domesti-bot/commit/e2eeead9abbcb6bc088b4d46a90182fd08c222d2))
* show device presence notices in the web UI with keep-checking and forget actions ([#867](https://github.com/the-hcma/domesti-bot/issues/867)) ([#871](https://github.com/the-hcma/domesti-bot/issues/871)) ([375651b](https://github.com/the-hcma/domesti-bot/commit/375651b700b60c1596ddb5e084a64e0150aabad6))
* spell out sunrise/sunset times and offsets in rule emails, logs and status text ([#830](https://github.com/the-hcma/domesti-bot/issues/830)) ([577b0ef](https://github.com/the-hcma/domesti-bot/commit/577b0eff724e1b3e21b070ca115fb0f54ab51428))
* treat a peer that keeps re-reporting an old fix as stationary in users_together ([#896](https://github.com/the-hcma/domesti-bot/issues/896)) ([#898](https://github.com/the-hcma/domesti-bot/issues/898)) ([a4d309c](https://github.com/the-hcma/domesti-bot/commit/a4d309c1bee22cb8de5f9242ea9fc84f5af7d246))


### Bug Fixes

* **deps:** batch updates including CVE fixes ([#892](https://github.com/the-hcma/domesti-bot/issues/892)) ([e524bde](https://github.com/the-hcma/domesti-bot/commit/e524bde3d105f9de8de1aec74f05bb703dad9e2c))
* **kasa:** support python-kasa 0.12 plain-HTTP SSL patch ([#931](https://github.com/the-hcma/domesti-bot/issues/931)) ([cb3362d](https://github.com/the-hcma/domesti-bot/commit/cb3362dc29e4076f399946180fdb2cd9f317f938))
* keep a cached EP1 sensor that answers neither the API nor ARP on a sweep ([#904](https://github.com/the-hcma/domesti-bot/issues/904)) ([8147147](https://github.com/the-hcma/domesti-bot/commit/8147147152387b5ddaef9546ec3bcd97ef04f843))
* keep a cached Kasa plug as an unresponsive tile when it loses power ([#867](https://github.com/the-hcma/domesti-bot/issues/867)) ([#868](https://github.com/the-hcma/domesti-bot/issues/868)) ([2eadde8](https://github.com/the-hcma/domesti-bot/commit/2eadde8ab106884d3ef90f53b0e672482627499b))
* keep an unreachable cached Sonos speaker as an unresponsive tile ([#876](https://github.com/the-hcma/domesti-bot/issues/876)) ([#882](https://github.com/the-hcma/domesti-bot/issues/882)) ([d375368](https://github.com/the-hcma/domesti-bot/commit/d3753680a47756d82f864d6e45bb549ac16db556))
* make the operator alert and presence notice banners readable in both color schemes ([#875](https://github.com/the-hcma/domesti-bot/issues/875)) ([#880](https://github.com/the-hcma/domesti-bot/issues/880)) ([4621fbc](https://github.com/the-hcma/domesti-bot/commit/4621fbc5b16f9f55170070481cd41c6af9bfeff4))
* read arrivals for users_arrived_together from observed entries at the rule's own accuracy limit ([#847](https://github.com/the-hcma/domesti-bot/issues/847)) ([#863](https://github.com/the-hcma/domesti-bot/issues/863)) ([b1e9376](https://github.com/the-hcma/domesti-bot/commit/b1e93769b7428b2a83cb3c18f34c14c80b29c5d4))
* **rules:** defer garage entry when users_together coverage is sparse ([#918](https://github.com/the-hcma/domesti-bot/issues/918)) ([e501adb](https://github.com/the-hcma/domesti-bot/commit/e501adbe200d94df57bb4c169171792e5dc09f38))
* **rules:** ignore a coarse outlier fix between good fixes when carrying togetherness ([#964](https://github.com/the-hcma/domesti-bot/issues/964)) ([334273d](https://github.com/the-hcma/domesti-bot/commit/334273d5a3fc721a97609c528fae435c171b16e2))
* **rules:** judge only the newest home Wi-Fi report for the pair verdict ([#941](https://github.com/the-hcma/domesti-bot/issues/941)) ([23f3ed8](https://github.com/the-hcma/domesti-bot/commit/23f3ed89c89f43a335af57d5b86491c6a1760fa0))
* **rules:** settle garage entry togetherness for a home Wi-Fi peer and a phone that goes quiet ([#933](https://github.com/the-hcma/domesti-bot/issues/933)) ([a949af6](https://github.com/the-hcma/domesti-bot/commit/a949af6799943f5db175301d800717b7ce14ca06))
* send My Tracks a reason it accepts for the unknown-togetherness location request ([#895](https://github.com/the-hcma/domesti-bot/issues/895)) ([#897](https://github.com/the-hcma/domesti-bot/issues/897)) ([c55911a](https://github.com/the-hcma/domesti-bot/commit/c55911a0a17f61cb3f687147c53ba7c99c5a498d))
* **systemd:** widen the ExecStartPost health window to 20 seconds ([#911](https://github.com/the-hcma/domesti-bot/issues/911)) ([#912](https://github.com/the-hcma/domesti-bot/issues/912)) ([8ae5f0c](https://github.com/the-hcma/domesti-bot/commit/8ae5f0c2cc2118eaf207d04cc1e68af01e8a2ca7))
* treat a far-away user with coarse fixes as apart, not unknown ([#890](https://github.com/the-hcma/domesti-bot/issues/890)) ([#894](https://github.com/the-hcma/domesti-bot/issues/894)) ([ae36bf4](https://github.com/the-hcma/domesti-bot/commit/ae36bf44cf06423de048b63908a48876a08f40ee))
* treat unknown togetherness as apart when not recently close ([#907](https://github.com/the-hcma/domesti-bot/issues/907)) ([88e790e](https://github.com/the-hcma/domesti-bot/commit/88e790e41b3a8f5ad873c09bfb4d682cf9b8affc))
* use the solid status fills under white text so dark mode meets 4.5:1 ([#881](https://github.com/the-hcma/domesti-bot/issues/881)) ([#902](https://github.com/the-hcma/domesti-bot/issues/902)) ([28bd2d8](https://github.com/the-hcma/domesti-bot/commit/28bd2d8a93dfd983c1429d7c7710d4e07f3ce67f))


### Documentation

* **agents:** point the merge instructions at scripts/dev/merge-stack ([#920](https://github.com/the-hcma/domesti-bot/issues/920)) ([0b90420](https://github.com/the-hcma/domesti-bot/commit/0b904200bf3f8efad0ae46819ad705f79d8663bc))
* **agents:** say merge-stack takes the top PR of a stack and forbid a hand-run gh stack merge ([#922](https://github.com/the-hcma/domesti-bot/issues/922)) ([989500d](https://github.com/the-hcma/domesti-bot/commit/989500d0332655ad7220087670725d74f9d4f7b1))
* **stacking:** keep only the merge-stack command in the quick reference ([#921](https://github.com/the-hcma/domesti-bot/issues/921)) ([73eb164](https://github.com/the-hcma/domesti-bot/commit/73eb1647d70bb28c7823310a0b2064d447cf7db6))

## [2.0.0](https://github.com/the-hcma/domesti-bot/compare/domesti-bot-v1.15.0...domesti-bot-v2.0.0) (2026-10-11)


### ⚠ BREAKING CHANGES

* resume Sonos zones from stream favorites ([#143](https://github.com/the-hcma/domesti-bot/issues/143))

### Features

* add daylight astronomical rule condition ([#421](https://github.com/the-hcma/domesti-bot/issues/421)) ([ea43e55](https://github.com/the-hcma/domesti-bot/commit/ea43e55184383793452857ebd4902be2f3fff919))
* add device-state rule conditions ([#309](https://github.com/the-hcma/domesti-bot/issues/309)) ([f001abd](https://github.com/the-hcma/domesti-bot/commit/f001abd96b0dae5900b258286d6d9bdaea44ec37))
* add devices_any_in_state and devices_all_in_state condition types ([#458](https://github.com/the-hcma/domesti-bot/issues/458)) ([3a835b8](https://github.com/the-hcma/domesti-bot/commit/3a835b8a75067b078063b0d2f936447bb24235be))
* add devices_any_in_state_for_s and fix away-garage false positive ([#454](https://github.com/the-hcma/domesti-bot/issues/454)) ([830eb51](https://github.com/the-hcma/domesti-bot/commit/830eb51b079458da4591bd56d2f4650e8b10a239))
* add devices_any_off rule condition ([#336](https://github.com/the-hcma/domesti-bot/issues/336)) ([d2331ab](https://github.com/the-hcma/domesti-bot/commit/d2331abd62845bbae727f6652b850c019c93f0f5))
* add diagnostic logging for rule evaluation skips and fires ([#283](https://github.com/the-hcma/domesti-bot/issues/283)) ([df276b4](https://github.com/the-hcma/domesti-bot/commit/df276b4d651263855331816b06e736673b287d59))
* add EP1 occupancy kind and sensor reading schema ([#527](https://github.com/the-hcma/domesti-bot/issues/527)) ([3162cd2](https://github.com/the-hcma/domesti-bot/commit/3162cd2897dde7bdc849ee1d7bba979886c945a8))
* add file-backed automation rules bundle and evaluator plan ([#221](https://github.com/the-hcma/domesti-bot/issues/221)) ([5875ee4](https://github.com/the-hcma/domesti-bot/commit/5875ee48c5102c083b74977e6076e3d4a06184c2))
* add fire_once_per_local_day for scheduled rules ([#311](https://github.com/the-hcma/domesti-bot/issues/311)) ([42fbd12](https://github.com/the-hcma/domesti-bot/commit/42fbd12cb7122ef1cc411b104d2ce5f215cb5bde))
* add geofence inside dwell condition for rules ([#307](https://github.com/the-hcma/domesti-bot/issues/307)) ([c9525fe](https://github.com/the-hcma/domesti-bot/commit/c9525fe1d26227bd94d4ee69120361b8ed56acf3))
* add participant map legend, colors, and live location polling ([#216](https://github.com/the-hcma/domesti-bot/issues/216)) ([5e83925](https://github.com/the-hcma/domesti-bot/commit/5e8392574d9a9b2cb3504c565084c0369aabdbf2))
* add scheduled cron rule trigger ([#308](https://github.com/the-hcma/domesti-bot/issues/308)) ([088feb1](https://github.com/the-hcma/domesti-bot/commit/088feb1b5bcc74ad3396c62ef036e0cd226e7d51))
* add shared toast and confirm dialog helpers ([#203](https://github.com/the-hcma/domesti-bot/issues/203)) ([2c74d46](https://github.com/the-hcma/domesti-bot/commit/2c74d4615c0a5b8be11dd987a902cd60aded9ea8))
* add users_min_distance_from_home_m condition ([#468](https://github.com/the-hcma/domesti-bot/issues/468)) ([a2a11cc](https://github.com/the-hcma/domesti-bot/commit/a2a11ccbc3d0bcba3d5905cedb030a421828978e))
* add Vizio SmartCast TV support ([#268](https://github.com/the-hcma/domesti-bot/issues/268)) ([cf9b874](https://github.com/the-hcma/domesti-bot/commit/cf9b874fe439bf50074a9ecb21873dd745a80e08))
* add vizio-set-mac REPL command ([#273](https://github.com/the-hcma/domesti-bot/issues/273)) ([624113a](https://github.com/the-hcma/domesti-bot/commit/624113a1df058233fb89a9812e76b7e96f0c5e08))
* add wait-for-copilot-review script and ship loop rule ([#303](https://github.com/the-hcma/domesti-bot/issues/303)) ([df9bddb](https://github.com/the-hcma/domesti-bot/commit/df9bddb79ac24ba7bffa9646d397a6fb39f708de))
* **api:** report stored secrets per key generation at GET /v1/settings/secrets-key ([#799](https://github.com/the-hcma/domesti-bot/issues/799)) ([e9a073e](https://github.com/the-hcma/domesti-bot/commit/e9a073ec67deb6eb9f48ffe1444ade7eedf0d21e))
* arm dwell rules on time-window eligibility ([#394](https://github.com/the-hcma/domesti-bot/issues/394)) ([876c9b7](https://github.com/the-hcma/domesti-bot/commit/876c9b77eb3b46238ef1bff46dc2f714f36424a8))
* Automations → Data per-sensor sampling with chart windows ([#599](https://github.com/the-hcma/domesti-bot/issues/599)) ([c5099e6](https://github.com/the-hcma/domesti-bot/commit/c5099e675ec67224626d137c34aa3aaeaf9e1dfa))
* Automations hub — mail tab, notify email, fixed dialog ([#181](https://github.com/the-hcma/domesti-bot/issues/181)) ([c23d79e](https://github.com/the-hcma/domesti-bot/commit/c23d79eac23fe546b18d3aae3cce158f8e1cae74))
* Automations hub v2 — Rules tab, mail domain, my-tracks participants ([#182](https://github.com/the-hcma/domesti-bot/issues/182)) ([a01f755](https://github.com/the-hcma/domesti-bot/commit/a01f755fe201510a8599cd29256d5238248e4751))
* **automations:** add before_sunset condition to bound afternoon windows ([#739](https://github.com/the-hcma/domesti-bot/issues/739)) ([60d367e](https://github.com/the-hcma/domesti-bot/commit/60d367ece50253ee72d3d43fa3a183cc0a66b2b3))
* **automations:** dark edge-triggered off for arrival lights (either person) ([#662](https://github.com/the-hcma/domesti-bot/issues/662)) ([361ea2d](https://github.com/the-hcma/domesti-bot/commit/361ea2db234611a1144ad673d50a4936eb7ec226))
* away shutdown rules, outside dwell, and multi-email notify ([#334](https://github.com/the-hcma/domesti-bot/issues/334)) ([57c5fe9](https://github.com/the-hcma/domesti-bot/commit/57c5fe902655cb8a91e9c4e87f8b2315ead4fec6))
* bold EP1 occupancy glyphs and list all families in About ([#657](https://github.com/the-hcma/domesti-bot/issues/657)) ([c055cbd](https://github.com/the-hcma/domesti-bot/commit/c055cbddf1f7a28e84e490531f5689b53e8a4404))
* **cli:** add the rotate-secrets REPL command and document key rotation ([#798](https://github.com/the-hcma/domesti-bot/issues/798)) ([686bb12](https://github.com/the-hcma/domesti-bot/commit/686bb1219fb0108ee9d2e795a280f4512f1be7b4))
* **cli:** pass an admin API key for execute-line and document the scoped keys in the unit files ([#807](https://github.com/the-hcma/domesti-bot/issues/807)) ([5a9b19d](https://github.com/the-hcma/domesti-bot/commit/5a9b19db18bd5a355d6e1f7ad191137f0733f56a))
* compact mail settings form with paired fields ([#195](https://github.com/the-hcma/domesti-bot/issues/195)) ([93245ec](https://github.com/the-hcma/domesti-bot/commit/93245ec48e3fa545bdd7b516241293cf8d988a58))
* compact remote and antenna icons for specialty Kasa plugs ([#494](https://github.com/the-hcma/domesti-bot/issues/494)) ([fe83403](https://github.com/the-hcma/domesti-bot/commit/fe83403631c5d91cc11fb58397b10a61d3585be5))
* conditions windows, rule ids, and My Tracks sync settings ([#192](https://github.com/the-hcma/domesti-bot/issues/192)) ([f77a398](https://github.com/the-hcma/domesti-bot/commit/f77a3981211224ef805516e6fffd43b80ac50a22))
* data chart follow-ups (occupancy axis, frequency, period nav, last week) ([#608](https://github.com/the-hcma/domesti-bot/issues/608)) ([a582700](https://github.com/the-hcma/domesti-bot/commit/a582700eb5e16059d6267ed71c60bc3bb892665c))
* defer geofence edge rules when GPS accuracy is poor ([#290](https://github.com/the-hcma/domesti-bot/issues/290)) ([8267591](https://github.com/the-hcma/domesti-bot/commit/826759147405cf9644e47f48b1dc2e6527109af1))
* defer rule-fire email until delayed device_actions finish ([#508](https://github.com/the-hcma/domesti-bot/issues/508)) ([1198424](https://github.com/the-hcma/domesti-bot/commit/1198424e6845bedc0eb908d292ae624cf91ef4a1))
* desktop Rules hub UI with mock data source ([#175](https://github.com/the-hcma/domesti-bot/issues/175)) ([c73b4ee](https://github.com/the-hcma/domesti-bot/commit/c73b4ee8c135e68095b829057a3954575aec1969))
* device-state rule trigger (closes [#388](https://github.com/the-hcma/domesti-bot/issues/388)) ([#389](https://github.com/the-hcma/domesti-bot/issues/389)) ([c05e3b1](https://github.com/the-hcma/domesti-bot/commit/c05e3b161155912728c9baf88f43cd654d860990))
* dispatch automation rule device actions and notifications ([#248](https://github.com/the-hcma/domesti-bot/issues/248)) ([ef26aea](https://github.com/the-hcma/domesti-bot/commit/ef26aea9460e07961c42dfc2e16135951553e1a4))
* dwell_satisfied trigger with curated dwell watches ([#391](https://github.com/the-hcma/domesti-bot/issues/391)) ([4d8eaf1](https://github.com/the-hcma/domesti-bot/commit/4d8eaf154c905a5efd1a5a26cdc8b6aac40a50cd))
* email unmarked device changes while vacation mode is armed ([#474](https://github.com/the-hcma/domesti-bot/issues/474)) ([09263a6](https://github.com/the-hcma/domesti-bot/commit/09263a65fe11efa9364bf18c47e0303f93b19b52))
* EP1 event-driven subscribe_states watcher ([#534](https://github.com/the-hcma/domesti-bot/issues/534)) ([7e27b8a](https://github.com/the-hcma/domesti-bot/commit/7e27b8a690aac85b4a837a0f0b95327d3c5f4908))
* EP1 header freshness colors and occupancy glyph ([#575](https://github.com/the-hcma/domesti-bot/issues/575)) ([54f694b](https://github.com/the-hcma/domesti-bot/commit/54f694b274e080a881e3425e2b862395ab508142))
* EP1 Homey plaintext, mDNS discovery, and live header ([#572](https://github.com/the-hcma/domesti-bot/issues/572)) ([c994d86](https://github.com/the-hcma/domesti-bot/commit/c994d86f470349b966da2d38a17e187b1568176d))
* EP1 occupied/clear rule conditions (read-only) ([#535](https://github.com/the-hcma/domesti-bot/issues/535)) ([5aac553](https://github.com/the-hcma/domesti-bot/commit/5aac553c82dac3b1175e3d908544e6d84cf07566))
* EP1 reading above/below rule conditions (JSON) ([#536](https://github.com/the-hcma/domesti-bot/issues/536)) ([9ff8196](https://github.com/the-hcma/domesti-bot/commit/9ff8196ac4d5595facebeb340d091527b9d54382))
* EP1 reading wakes for device_state rules (slice of [#670](https://github.com/the-hcma/domesti-bot/issues/670)) ([#668](https://github.com/the-hcma/domesti-bot/issues/668)) ([dbd0a48](https://github.com/the-hcma/domesti-bot/commit/dbd0a48303a2a2594e3fa21211e5363443451045))
* EP1 Settings bluetooth_proxy enable/disable + Enable and Test ([#591](https://github.com/the-hcma/domesti-bot/issues/591)) ([#592](https://github.com/the-hcma/domesti-bot/issues/592)) ([0a0af7a](https://github.com/the-hcma/domesti-bot/commit/0a0af7a51d78b7088d7cdf68e166b80efa13a026))
* EP1 Settings calibration offsets and Target device ([#578](https://github.com/the-hcma/domesti-bot/issues/578)) ([cc8984f](https://github.com/the-hcma/domesti-bot/commit/cc8984f8f504d65cb33a0b1416a48047cb8cbcc1))
* EP1 Settings mmWave occupancy tuning ([#582](https://github.com/the-hcma/domesti-bot/issues/582)) ([#584](https://github.com/the-hcma/domesti-bot/issues/584)) ([6862798](https://github.com/the-hcma/domesti-bot/commit/6862798ca37450e0cb3688c9d52c9bbb471952c7))
* Ep1DeviceManager discovery cache and Noise PSK credentials ([#533](https://github.com/the-hcma/domesti-bot/issues/533)) ([efcebdd](https://github.com/the-hcma/domesti-bot/commit/efcebdda92663cb9e82bf7c936263a8acb75b16c))
* evaluate evening-interior rule at window arm and on arrival ([#379](https://github.com/the-hcma/domesti-bot/issues/379)) ([#380](https://github.com/the-hcma/domesti-bot/issues/380)) ([940c278](https://github.com/the-hcma/domesti-bot/commit/940c278d157e91937246ac70ce31280f3f74d076))
* evening interior lights on geofence enter with daily cap ([#375](https://github.com/the-hcma/domesti-bot/issues/375)) ([9d24028](https://github.com/the-hcma/domesti-bot/commit/9d24028ec484cf697c832d536663a4c42fc8a9fe))
* example rule for dark daylight house lights ([#554](https://github.com/the-hcma/domesti-bot/issues/554)) ([#555](https://github.com/the-hcma/domesti-bot/issues/555)) ([618f555](https://github.com/the-hcma/domesti-bot/commit/618f5557c67198af08af09c943534fb17bfcef4f))
* expose Kasa ambient brightness limit and Motion ADC sensors ([#620](https://github.com/the-hcma/domesti-bot/issues/620)) ([4b2fe85](https://github.com/the-hcma/domesti-bot/commit/4b2fe85018036e396f817ba375f21e95960e83e5))
* extend rule device conditions to Sonos and Vizio ([#322](https://github.com/the-hcma/domesti-bot/issues/322)) ([65d46f4](https://github.com/the-hcma/domesti-bot/commit/65d46f48128c56309000773d54582d29d87bebca))
* give after_local_time rules a daily eligibility wake ([#714](https://github.com/the-hcma/domesti-bot/issues/714)) ([a163c62](https://github.com/the-hcma/domesti-bot/commit/a163c62d8cdbc0a1cb213a301e74103a5ca2f8c4))
* green success / red failure for toasts and Settings status ([#618](https://github.com/the-hcma/domesti-bot/issues/618)) ([ccb3f19](https://github.com/the-hcma/domesti-bot/commit/ccb3f19d2e7ea74b5f208cd7237658aa05d5a1e6))
* hide-on-mobile prefs and device properties context menu ([#489](https://github.com/the-hcma/domesti-bot/issues/489)) ([9e498f3](https://github.com/the-hcma/domesti-bot/commit/9e498f39bfce6e2f4b69cc0d86e678ebfab3c5be))
* household members, shared home WiFi, dual map column on Users ([#551](https://github.com/the-hcma/domesti-bot/issues/551)) ([9c617c7](https://github.com/the-hcma/domesti-bot/commit/9c617c73849b10414277bce2853653bb426b337b))
* human-friendly ui-action log messages ([#420](https://github.com/the-hcma/domesti-bot/issues/420)) ([1bdeef4](https://github.com/the-hcma/domesti-bot/commit/1bdeef4408de656e02f07dc0fba0d26d666217d0))
* human-readable rule cards with top enable toggle ([#200](https://github.com/the-hcma/domesti-bot/issues/200)) ([e42a201](https://github.com/the-hcma/domesti-bot/commit/e42a2011c8a468d7715555c16d7e8040097e93b4))
* ignore expected device changes on device_state rules ([#695](https://github.com/the-hcma/domesti-bot/issues/695)) ([ef34dcd](https://github.com/the-hcma/domesti-bot/commit/ef34dcd2cf968d941f7fdc670d59b4f03104cdef))
* improve My Tracks sync UI and participant locations ([#202](https://github.com/the-hcma/domesti-bot/issues/202)) ([e52a116](https://github.com/the-hcma/domesti-bot/commit/e52a116ebcad89afa2d24b10f30afc53e35c79a7))
* improve rule notification emails with device state and deep links ([#354](https://github.com/the-hcma/domesti-bot/issues/354)) ([7e6a586](https://github.com/the-hcma/domesti-bot/commit/7e6a58636763ae5fe66c5ddfd33ab4f1b82ac9cc))
* improve Settings Device Discovery roster and progress UX ([#686](https://github.com/the-hcma/domesti-bot/issues/686)) ([2da07e9](https://github.com/the-hcma/domesti-bot/commit/2da07e98d07fe3b48821ad26b154b244cda8f31f))
* include noticed/fired/reaction timing in rule fire emails ([#697](https://github.com/the-hcma/domesti-bot/issues/697)) ([95a7e4c](https://github.com/the-hcma/domesti-bot/commit/95a7e4c4092afcebfa6cd6fe872fa8865536e519))
* ingest location metadata, home WiFi roster, and BSSID presence ([#351](https://github.com/the-hcma/domesti-bot/issues/351)) ([564ed64](https://github.com/the-hcma/domesti-bot/commit/564ed640bc7f5ea8ef712f77aef46a7cf1c48425))
* Kasa KLAP credentials in Settings and encrypted CLI ([#397](https://github.com/the-hcma/domesti-bot/issues/397)) ([3526b46](https://github.com/the-hcma/domesti-bot/commit/3526b46fef1debd4193f38a0fa97ef896c3f1651))
* Leaflet geofence map editor in Rules hub ([#176](https://github.com/the-hcma/domesti-bot/issues/176)) ([dbe24e0](https://github.com/the-hcma/domesti-bot/commit/dbe24e0a5fc54413fbe6a7664f4988e5cbb3c523))
* link Conditions sunset/sunrise home location to geofence ([#186](https://github.com/the-hcma/domesti-bot/issues/186)) ([c0d7d57](https://github.com/the-hcma/domesti-bot/commit/c0d7d575d82436d540a9e255d0fa03cae4edf37e))
* live My Tracks sync via generic admin export routes ([#197](https://github.com/the-hcma/domesti-bot/issues/197)) ([d541675](https://github.com/the-hcma/domesti-bot/commit/d541675dff7a9e4f0cfc3f2b0720dc53505fab91))
* load operator automation-rules.json from XDG config ([#630](https://github.com/the-hcma/domesti-bot/issues/630)) ([9c18ea1](https://github.com/the-hcma/domesti-bot/commit/9c18ea1dc536e45ae31aa91060aa8c9c3b186efa))
* log streamed bool flips and device dwell streaks ([#701](https://github.com/the-hcma/domesti-bot/issues/701)) ([a18d696](https://github.com/the-hcma/domesti-bot/commit/a18d696ca035cb39cf6100a30e18ade196a821d8))
* log UI device actions and tighten offline detection ([#414](https://github.com/the-hcma/domesti-bot/issues/414)) ([7f2de37](https://github.com/the-hcma/domesti-bot/commit/7f2de37258a2cf35e3a5209312a729cf5533f597))
* make home location a first-class distance reference ([#466](https://github.com/the-hcma/domesti-bot/issues/466)) ([a3b0ac1](https://github.com/the-hcma/domesti-bot/commit/a3b0ac19759925a8f284fa13adcd2fa525008576))
* mark expected device changes from UI and rules ([#469](https://github.com/the-hcma/domesti-bot/issues/469)) ([0083559](https://github.com/the-hcma/domesti-bot/commit/0083559b1272b86d5bcd66e691b507ea98c32d92))
* mock EP1 header status strip on dashboard ([#537](https://github.com/the-hcma/domesti-bot/issues/537)) ([4826f49](https://github.com/the-hcma/domesti-bot/commit/4826f4919f7bb09fa093f3fba1909837bd6dfdb7))
* my-tracks pairing, location webhooks, and history retention ([#209](https://github.com/the-hcma/domesti-bot/issues/209)) ([0de44d9](https://github.com/the-hcma/domesti-bot/commit/0de44d98e3f1673398c69d220913fa6e85d30fa5))
* on-demand location requests via my-tracks for geofence accuracy ([#361](https://github.com/the-hcma/domesti-bot/issues/361)) ([e0353d9](https://github.com/the-hcma/domesti-bot/commit/e0353d94284d1f7539595a18715a703f27bec609))
* once-per-day email when rule device labels go stale ([#624](https://github.com/the-hcma/domesti-bot/issues/624)) ([7fc049d](https://github.com/the-hcma/domesti-bot/commit/7fc049d8a71cd4122ce455113adb5e11ea7d16e8))
* operational SMTP settings API and Mail tab wire-up ([#183](https://github.com/the-hcma/domesti-bot/issues/183)) ([549527a](https://github.com/the-hcma/domesti-bot/commit/549527aa15b980f17ee1cc56f8a61bd948604706))
* optional delay_s on rule device_actions for sequenced fires ([#499](https://github.com/the-hcma/domesti-bot/issues/499)) ([453306e](https://github.com/the-hcma/domesti-bot/commit/453306e1a3a7fbed172b6e67fcc9ff48cda83bc7))
* overnight EP1 occupancy false-positive calibrator ([#626](https://github.com/the-hcma/domesti-bot/issues/626)) ([830f52a](https://github.com/the-hcma/domesti-bot/commit/830f52a207a26bc5f43af3bc45ecf005026a073c))
* persist geofence transition state across restarts ([#317](https://github.com/the-hcma/domesti-bot/issues/317)) ([85af553](https://github.com/the-hcma/domesti-bot/commit/85af55376e2f09107c0edc5fe4ed65438b749aff))
* persist rule last-fired status and debounce geofence re-entry ([#282](https://github.com/the-hcma/domesti-bot/issues/282)) ([ec075c0](https://github.com/the-hcma/domesti-bot/commit/ec075c072008aebf8a4f24155d531871b62f800a))
* polish automations UI layout, toasts, and rule editor ([#204](https://github.com/the-hcma/domesti-bot/issues/204)) ([848c1cf](https://github.com/the-hcma/domesti-bot/commit/848c1cfab1e3396ae9b6ce3ae183b0803a595754))
* polish sensor chart units, density, title, and last value ([#609](https://github.com/the-hcma/domesti-bot/issues/609)) ([b15f7bb](https://github.com/the-hcma/domesti-bot/commit/b15f7bbc35068666d313d675cd1ffb4d2f75d6ab))
* poll devices concurrently within each state watcher family ([#416](https://github.com/the-hcma/domesti-bot/issues/416)) ([f238c48](https://github.com/the-hcma/domesti-bot/commit/f238c48095a38dd85c1366d927042224fa0f1595))
* presence conn type, accuracy edge gate, and low-accuracy WiFi home ([#327](https://github.com/the-hcma/domesti-bot/issues/327)) ([8b99b5c](https://github.com/the-hcma/domesti-bot/commit/8b99b5c4de31e347a2885acfc16da575a4ce15d2))
* proactive location monitoring — stale watchdog + geofence approach mode ([#363](https://github.com/the-hcma/domesti-bot/issues/363)) ([073642b](https://github.com/the-hcma/domesti-bot/commit/073642be1a0d96b350ad510f28eac5421f6e92db))
* read-only automation rule inspector in Automations UI ([#227](https://github.com/the-hcma/domesti-bot/issues/227)) ([84db43e](https://github.com/the-hcma/domesti-bot/commit/84db43ef9e16b57b4dc30f0827d62563142eb4dd))
* refine Rules hub UX — menu, status drill-down, device actions ([#179](https://github.com/the-hcma/domesti-bot/issues/179)) ([e4599e2](https://github.com/the-hcma/domesti-bot/commit/e4599e23b781380ab34675a6053d1bf2baa84649))
* require MAC device_id in automation rules ([#511](https://github.com/the-hcma/domesti-bot/issues/511)) ([1b31626](https://github.com/the-hcma/domesti-bot/commit/1b31626acf27a76c3bce718599222230e7e72e42))
* restructure Kasa motion UI and expose linger timeout ([#615](https://github.com/the-hcma/domesti-bot/issues/615)) ([f23340f](https://github.com/the-hcma/domesti-bot/commit/f23340f3166edfba2b53b92f40acad4d421a21e2))
* resume Sonos zones from domesti-secrets stream favorites ([#141](https://github.com/the-hcma/domesti-bot/issues/141)) ([140dbcf](https://github.com/the-hcma/domesti-bot/commit/140dbcfdb963e0241e6695e72c2e06db54cc6ef6))
* resume Sonos zones from stream favorites ([#143](https://github.com/the-hcma/domesti-bot/issues/143)) ([67690f2](https://github.com/the-hcma/domesti-bot/commit/67690f2856f6ecf84aac0b6d2eacc585ded9bf28))
* retention single-line UI, prune confirm, chart title right ([#610](https://github.com/the-hcma/domesti-bot/issues/610)) ([3b4c4c2](https://github.com/the-hcma/domesti-bot/commit/3b4c4c2caae594aec0b230d68f3fbfde675c2830))
* reveal stored Kasa password in Settings (closes [#400](https://github.com/the-hcma/domesti-bot/issues/400)) ([#405](https://github.com/the-hcma/domesti-bot/issues/405)) ([d6f35a2](https://github.com/the-hcma/domesti-bot/commit/d6f35a2eaa261c4c286d41b7f54fbe6372daf15e))
* rule evaluator on location ingest with server runtime singleton ([#249](https://github.com/the-hcma/domesti-bot/issues/249)) ([e5896e3](https://github.com/the-hcma/domesti-bot/commit/e5896e3d0d6e3eecda714773d453f77e65667131))
* Rules hub polish — wider layout, Conditions tab, menu fix ([#180](https://github.com/the-hcma/domesti-bot/issues/180)) ([f678932](https://github.com/the-hcma/domesti-bot/commit/f6789325c6af425e0b39737b3a213b226ef75149))
* rules UI types, mock fixtures, and data source ([#174](https://github.com/the-hcma/domesti-bot/issues/174)) ([4a70dad](https://github.com/the-hcma/domesti-bot/commit/4a70dadcb6f0c9a8201073ee3a398382d0c6f639))
* schedule astronomical rules via daily materialized cron ([#358](https://github.com/the-hcma/domesti-bot/issues/358)) ([dc3751e](https://github.com/the-hcma/domesti-bot/commit/dc3751e86fecdf842286d48956b5137d6a0e218d))
* **security:** accept a Fernet key list and re-encrypt stored secrets atomically (MultiFernet) ([#797](https://github.com/the-hcma/domesti-bot/issues/797)) ([5684d29](https://github.com/the-hcma/domesti-bot/commit/5684d29df3c7fbb1badf5ca883759b40cc161c1e))
* **security:** browser hardening headers and a secret change audit log ([#781](https://github.com/the-hcma/domesti-bot/issues/781)) ([ae35994](https://github.com/the-hcma/domesti-bot/commit/ae3599434653445adbec2f2683273ce0d873f262))
* **security:** lock down settings secrets with strict contract tests and tolerant resolvers ([#788](https://github.com/the-hcma/domesti-bot/issues/788)) ([b1a7d81](https://github.com/the-hcma/domesti-bot/commit/b1a7d81a228829f79f3031c299f6eca985bbfaae))
* **security:** log secret changes before the commit and after a rollback, not only after the commit ([#824](https://github.com/the-hcma/domesti-bot/issues/824)) ([46af878](https://github.com/the-hcma/domesti-bot/commit/46af87838e0167affd1853e4ca4b684f86bcfc76))
* **security:** make the EP1 Noise pre-shared key write-only ([#785](https://github.com/the-hcma/domesti-bot/issues/785)) ([7566ab1](https://github.com/the-hcma/domesti-bot/commit/7566ab106088c5e18d31b00e5f987491d3e31346))
* **security:** make the GoTailwind token write-only ([#783](https://github.com/the-hcma/domesti-bot/issues/783)) ([13ac45a](https://github.com/the-hcma/domesti-bot/commit/13ac45a90d80b881b68145d00f6d9a3a707cabc9))
* **security:** make the Kasa account password write-only ([#782](https://github.com/the-hcma/domesti-bot/issues/782)) ([d9a3eec](https://github.com/the-hcma/domesti-bot/commit/d9a3eece172e1abb98b7f406598742a19ad71cd6))
* **security:** make the Vizio per-TV token write-only ([#784](https://github.com/the-hcma/domesti-bot/issues/784)) ([25458c5](https://github.com/the-hcma/domesti-bot/commit/25458c57f0c54c6ad437adb7cc25a1d474ea7704))
* **security:** pair with relay protocol 2 (stage, probe, activate, reconcile) ([#809](https://github.com/the-hcma/domesti-bot/issues/809)) ([e3a4f54](https://github.com/the-hcma/domesti-bot/commit/e3a4f5451adcbf0357a384767c2d952ac3816d9d))
* **security:** present the outbound relay key, revoke the previous key and show the protocol in the panel ([#810](https://github.com/the-hcma/domesti-bot/issues/810)) ([546563b](https://github.com/the-hcma/domesti-bot/commit/546563b185b1b6023d40c4af885a93cb4105af56))
* **security:** refuse plain HTTP to public hosts when pairing and warn about it on the LAN ([#819](https://github.com/the-hcma/domesti-bot/issues/819)) ([f8e6e5c](https://github.com/the-hcma/domesti-bot/commit/f8e6e5cf2507cb6384dc151a981f6171b601263d))
* **security:** scope API keys (read, control, admin) with an optiona… ([#804](https://github.com/the-hcma/domesti-bot/issues/804)) ([897b06d](https://github.com/the-hcma/domesti-bot/commit/897b06d06f863b98d1d6d530c977db8bba46443d))
* **security:** stop returning the my-tracks relay key ([#786](https://github.com/the-hcma/domesti-bot/issues/786)) ([dfe7b9a](https://github.com/the-hcma/domesti-bot/commit/dfe7b9ad98f930c377d1ac2d529f8a2c2518e200))
* **security:** verifier-only inbound relay key and staged keys (protocol 2 storage) ([#808](https://github.com/the-hcma/domesti-bot/issues/808)) ([83a05b2](https://github.com/the-hcma/domesti-bot/commit/83a05b2a54cd4ddb8103037534fd195f0994689a))
* **security:** write-only secrets foundation, contract tests and a 422 that never echoes input ([#780](https://github.com/the-hcma/domesti-bot/issues/780)) ([6d7b77c](https://github.com/the-hcma/domesti-bot/commit/6d7b77c329666c8179f38a5805f94aac4d677927))
* seed geofence dwell state from location history on restart ([#316](https://github.com/the-hcma/domesti-bot/issues/316)) ([43f87ce](https://github.com/the-hcma/domesti-bot/commit/43f87ce9bec6fdbd3aa8051b90a40c518bd9c27e))
* send Cache-Control: no-store on all /v1/settings responses ([#726](https://github.com/the-hcma/domesti-bot/issues/726)) ([e5d08e3](https://github.com/the-hcma/domesti-bot/commit/e5d08e36e67c0df010da6c6f313a01612d069583))
* separate fix_at from reported_at for presence locations ([#371](https://github.com/the-hcma/domesti-bot/issues/371)) ([727bfa8](https://github.com/the-hcma/domesti-bot/commit/727bfa8c479034057b2c5ca0115cd663dea82933))
* serve automation rules JSON to Automations UI ([#222](https://github.com/the-hcma/domesti-bot/issues/222)) ([339c784](https://github.com/the-hcma/domesti-bot/commit/339c784ac0ebd7d34d6b221471c48faeea298f57))
* server rule conditions and GET /v1/rules/status ([#229](https://github.com/the-hcma/domesti-bot/issues/229)) ([c64677c](https://github.com/the-hcma/domesti-bot/commit/c64677c3cebdfdd81e5e016f82476bfe6c285d62))
* Settings → Kasa PIR/ambient motion tuning ([#611](https://github.com/the-hcma/domesti-bot/issues/611)) ([8404e7c](https://github.com/the-hcma/domesti-bot/commit/8404e7cbbcd07406101de26451f3395c2db5a6b3))
* Settings Device Discovery refresh with new-device reporting ([#683](https://github.com/the-hcma/domesti-bot/issues/683)) ([ff8dacf](https://github.com/the-hcma/domesti-bot/commit/ff8dacf6943b560f92333b62d2a3ab8618ec6e2c))
* show device display_name with MAC in rules and emails ([#515](https://github.com/the-hcma/domesti-bot/issues/515)) ([fcecac0](https://github.com/the-hcma/domesti-bot/commit/fcecac0c31a7d19a3d3b96ae5f109aaebba1a05a))
* show dismissible SMTP failure banner in web UI ([#341](https://github.com/the-hcma/domesti-bot/issues/341)) ([3c90faa](https://github.com/the-hcma/domesti-bot/commit/3c90faa8997ec49d39a4a348df8900db13536e03))
* show home timezone on rule-fire email timeline stamps ([#510](https://github.com/the-hcma/domesti-bot/issues/510)) ([6f76fbf](https://github.com/the-hcma/domesti-bot/commit/6f76fbf6e91c057a1a3d93a40817ecdd8c6c7af9))
* show Vizio MAC address in Setup panel ([#272](https://github.com/the-hcma/domesti-bot/issues/272)) ([2e66ef7](https://github.com/the-hcma/domesti-bot/commit/2e66ef756aa1d1a1b7bd9b2561bab021ed90dc81))
* simplify rule email device action summary ([#359](https://github.com/the-hcma/domesti-bot/issues/359)) ([4d96d71](https://github.com/the-hcma/domesti-bot/commit/4d96d71658ea8ac679b55bbb813473632fe996dc))
* simplify Status tab and drill into Rules rule detail ([#230](https://github.com/the-hcma/domesti-bot/issues/230)) ([506c584](https://github.com/the-hcma/domesti-bot/commit/506c584c12f07888794e540de4c470a0a9acb622))
* start CLI before discovery and complete devices as Name (mac) ([#650](https://github.com/the-hcma/domesti-bot/issues/650)) ([3ce673b](https://github.com/the-hcma/domesti-bot/commit/3ce673be18b19e679f2da3cfaa5283729bdc8c2c))
* surface GoTailwind hub model / firmware in Settings → GoTailwind ([#723](https://github.com/the-hcma/domesti-bot/issues/723)) ([cd6d5d4](https://github.com/the-hcma/domesti-bot/commit/cd6d5d404b1b7433cb4aa82de9b227e062dd44b6))
* sync UI device rosters from discovery cache ([#484](https://github.com/the-hcma/domesti-bot/issues/484)) ([380cec2](https://github.com/the-hcma/domesti-bot/commit/380cec287611e5eba34f22e5a491a5c24a4dec2c))
* tabbed Settings hub and domain-only My Tracks config ([#196](https://github.com/the-hcma/domesti-bot/issues/196)) ([7259079](https://github.com/the-hcma/domesti-bot/commit/7259079146f3a7919f4983f3de2b1f261133e31c))
* Test button on Settings auth cards ([#402](https://github.com/the-hcma/domesti-bot/issues/402)) ([7f42636](https://github.com/the-hcma/domesti-bot/commit/7f42636dccbf19514281a379297dda5785f7725d))
* tighten Data tab layout and add chart axes/tooltips ([#606](https://github.com/the-hcma/domesti-bot/issues/606)) ([d64af0b](https://github.com/the-hcma/domesti-bot/commit/d64af0bf9102fa3364a257d0383c1ee61d8c4cc2))
* treat unresponsive off actions as probable successes ([#340](https://github.com/the-hcma/domesti-bot/issues/340)) ([ffa8931](https://github.com/the-hcma/domesti-bot/commit/ffa893159be00bdc079265ec3dc9dbffec34780d))
* trust dwell timers with 10-minute location walkback ([#350](https://github.com/the-hcma/domesti-bot/issues/350)) ([430478d](https://github.com/the-hcma/domesti-bot/commit/430478d2ea71d1aeaf9f8dd14b68b7a45ac33567))
* unified body-less POST /v1/ui/devices/{family_id}/{device_id}/toggle ([#431](https://github.com/the-hcma/domesti-bot/issues/431)) ([5842d60](https://github.com/the-hcma/domesti-bot/commit/5842d6043b81610a3f1590875b89d19731ae3bac))
* unified participant presence map with filters and zoom ([#185](https://github.com/the-hcma/domesti-bot/issues/185)) ([9761ca1](https://github.com/the-hcma/domesti-bot/commit/9761ca15419a045d097a365708216b1c9abfa125))
* use MAC as primary device id across families ([#501](https://github.com/the-hcma/domesti-bot/issues/501)) ([2bdeb35](https://github.com/the-hcma/domesti-bot/commit/2bdeb3575ebe0a52048c9309123f55917701c398))
* vacation mode latch with hysteresis and transition emails ([#471](https://github.com/the-hcma/domesti-bot/issues/471)) ([260a796](https://github.com/the-hcma/domesti-bot/commit/260a796c861768b597a46e1779ff34f26cc8be8e))
* vacation optional transition emails and home-geofence disarm ([#479](https://github.com/the-hcma/domesti-bot/issues/479)) ([0a2cdc1](https://github.com/the-hcma/domesti-bot/commit/0a2cdc1bf7901f4557edda41e9c29e9f4cdafc58))
* vacation test samples for arm, disarm, and anomaly ([#480](https://github.com/the-hcma/domesti-bot/issues/480)) ([ef4f0d8](https://github.com/the-hcma/domesti-bot/commit/ef4f0d82c8c76d5c9f99865dbeefb42bedcdeed7))
* wake device_state rules by EP1 reading kind and local_time_window ([#673](https://github.com/the-hcma/domesti-bot/issues/673)) ([1911683](https://github.com/the-hcma/domesti-bot/commit/191168329146cb9e5ef8842baac7abed70a17384))
* **web:** ask for the admin key when the server needs it and keep it in memory ([#805](https://github.com/the-hcma/domesti-bot/issues/805)) ([b2d50a7](https://github.com/the-hcma/domesti-bot/commit/b2d50a7a659fa0f1f12d4f5f0302834915e42ad9))
* **web:** compact Automations Users home location and WiFi layout ([#550](https://github.com/the-hcma/domesti-bot/issues/550)) ([552686c](https://github.com/the-hcma/domesti-bot/commit/552686cb8a0afecb8a72a0910b9af906a4444881))
* WiFi dwell presence, history backfill, and 10m scheduled eval ([#332](https://github.com/the-hcma/domesti-bot/issues/332)) ([35e005b](https://github.com/the-hcma/domesti-bot/commit/35e005b068e8169e88eaef6c440bd1fe1dd5d93d))
* windowed astronomical repeat schedule for evening interior lights ([#364](https://github.com/the-hcma/domesti-bot/issues/364)) ([c8ee721](https://github.com/the-hcma/domesti-bot/commit/c8ee7211049ba4184d2f387a6f7f9b92b297a5b9))
* wire Mail tab to live SMTP API ([#187](https://github.com/the-hcma/domesti-bot/issues/187)) ([6eade78](https://github.com/the-hcma/domesti-bot/commit/6eade78421ea1f9147cf19ee5f7b6b40d446c626))


### Bug Fixes

* add clear-mode web ui contrast contract ([#639](https://github.com/the-hcma/domesti-bot/issues/639)) ([e0bbead](https://github.com/the-hcma/domesti-bot/commit/e0bbead2b8f541b23865436bb07474c5984d9463))
* align log columns and show locale timestamps in UI ([#214](https://github.com/the-hcma/domesti-bot/issues/214)) ([9e98a5d](https://github.com/the-hcma/domesti-bot/commit/9e98a5dd8b3dce2c2bbfe5494bb5fa25b8ae38e5))
* **api:** make CORS opt-in via DOMESTI_CORS_ORIGINS instead of a credentialed wildcard ([#796](https://github.com/the-hcma/domesti-bot/issues/796)) ([a0e3f23](https://github.com/the-hcma/domesti-bot/commit/a0e3f23b83feca5655f9f6ef10d3a74a1eeb05ea))
* Automations dialog theme and default mail domain from UI URL ([#190](https://github.com/the-hcma/domesti-bot/issues/190)) ([f830441](https://github.com/the-hcma/domesti-bot/commit/f830441e5d2024f9ccbdd6d002478071c6e8dcbc))
* bound after-sunset and before-sunrise windows at midnight ([#194](https://github.com/the-hcma/domesti-bot/issues/194)) ([f5a70b7](https://github.com/the-hcma/domesti-bot/commit/f5a70b707725a4ab2ecb0cdb0c3174e0efcaef27))
* cap Vizio bootstrap WoL wait and improve discovery logging ([#295](https://github.com/the-hcma/domesti-bot/issues/295)) ([9a3c235](https://github.com/the-hcma/domesti-bot/commit/9a3c23524995e4997327744d257c38c5d472e850))
* **ci:** delete Graphite MQ staging branches when PR closes ([#233](https://github.com/the-hcma/domesti-bot/issues/233)) ([331c597](https://github.com/the-hcma/domesti-bot/commit/331c597dd6c78d03b827469b0a558ead6c8ccdc7))
* **ci:** key CI concurrency on head SHA ([#240](https://github.com/the-hcma/domesti-bot/issues/240)) ([a28eb49](https://github.com/the-hcma/domesti-bot/commit/a28eb492b9712268b04e09364e7acc3038131191))
* **ci:** key CI concurrency on head SHA ([#346](https://github.com/the-hcma/domesti-bot/issues/346)) ([2ada203](https://github.com/the-hcma/domesti-bot/commit/2ada203650e15ae48921b5a8f61d4a8278193efb))
* **ci:** publish release-please checks correctly ([#128](https://github.com/the-hcma/domesti-bot/issues/128)) ([40f551d](https://github.com/the-hcma/domesti-bot/commit/40f551d3fbadf0235657b449c1dc4a0b323a55a2))
* **ci:** publish required checks on release-please PRs ([#127](https://github.com/the-hcma/domesti-bot/issues/127)) ([7ccb593](https://github.com/the-hcma/domesti-bot/commit/7ccb593148b04cd3a68d5183f6f369f6fc895207))
* **ci:** run CI after Graphite restack without push fallback ([#252](https://github.com/the-hcma/domesti-bot/issues/252)) ([63c9757](https://github.com/the-hcma/domesti-bot/commit/63c9757c0ea8cc3bdb1208e31d303b307edae767))
* **ci:** run CI on Graphite restack (push fallback + guard dedup) ([#255](https://github.com/the-hcma/domesti-bot/issues/255)) ([64f4d34](https://github.com/the-hcma/domesti-bot/commit/64f4d34c501fb8b8ee89f47701b84a5b0aa9cb23))
* **ci:** run release-PR checks on reopen ([#126](https://github.com/the-hcma/domesti-bot/issues/126)) ([8d1d869](https://github.com/the-hcma/domesti-bot/commit/8d1d869e08fef46fad90068393dab341006224cd))
* **ci:** run required checks on Release Please PRs ([#125](https://github.com/the-hcma/domesti-bot/issues/125)) ([28fe3e6](https://github.com/the-hcma/domesti-bot/commit/28fe3e64d0255ce7df9be56eb99d611cba5803f3))
* **ci:** skip duplicate push CI when an open PR exists ([#275](https://github.com/the-hcma/domesti-bot/issues/275)) ([744d054](https://github.com/the-hcma/domesti-bot/commit/744d0549322654834757504bd1fa519161e56e5c))
* **ci:** skip duplicate push CI when an open PR exists ([#300](https://github.com/the-hcma/domesti-bot/issues/300)) ([1b4b2d0](https://github.com/the-hcma/domesti-bot/commit/1b4b2d0dd008507da0b303a6cb6aba7d0fa03156))
* **ci:** sync canonical secret-scan script ([#223](https://github.com/the-hcma/domesti-bot/issues/223)) ([d1e4894](https://github.com/the-hcma/domesti-bot/commit/d1e4894bfce332e4576a7b73645ef5cd8f7c799b))
* **ci:** sync canonical secret-scan script ([#231](https://github.com/the-hcma/domesti-bot/issues/231)) ([e1a6a5a](https://github.com/the-hcma/domesti-bot/commit/e1a6a5abe0ab28ee9b1ca85534393207c51292d2))
* **ci:** sync canonical secret-scan script ([#585](https://github.com/the-hcma/domesti-bot/issues/585)) ([bcfd46d](https://github.com/the-hcma/domesti-bot/commit/bcfd46dfb84119acbcf2a43fc0efdbab8f8b3158))
* **ci:** sync uv.lock version via Release Please extra-files ([#602](https://github.com/the-hcma/domesti-bot/issues/602)) ([1cbac2e](https://github.com/the-hcma/domesti-bot/commit/1cbac2ea97870d9430bb455621447ef70b482e74))
* **ci:** use canonical secret-scan job ([#224](https://github.com/the-hcma/domesti-bot/issues/224)) ([f214545](https://github.com/the-hcma/domesti-bot/commit/f214545044d877c5797f33de8704dd53e03cf04a))
* **ci:** verify PyPI release via version JSON API ([#321](https://github.com/the-hcma/domesti-bot/issues/321)) ([9fb8ec3](https://github.com/the-hcma/domesti-bot/commit/9fb8ec3d484ab4bff3a99a55e889ad60a14b5f82))
* clamp dwell duration and fire timing to rule eligibility instant ([#712](https://github.com/the-hcma/domesti-bot/issues/712)) ([5cb3189](https://github.com/the-hcma/domesti-bot/commit/5cb31895c0dca6d9a5b83f091e83ffb1516fa095))
* clamp geofence dwell duration and deferred GPS-edge timing to rule eligibility instant ([#713](https://github.com/the-hcma/domesti-bot/issues/713)) ([0b2beb7](https://github.com/the-hcma/domesti-bot/commit/0b2beb7c22b93bcf2d9ea565c4238e5a044c0c14))
* clamp temporal gates nested directly under an any-group ([#718](https://github.com/the-hcma/domesti-bot/issues/718)) ([7c8a039](https://github.com/the-hcma/domesti-bot/commit/7c8a039df5039684d90f697a7d21cac286d69794))
* clarify vacation emails and polish Automations → Vacation UI ([#472](https://github.com/the-hcma/domesti-bot/issues/472)) ([7306201](https://github.com/the-hcma/domesti-bot/commit/73062016d2b42b48cfda72185a983b6d12e43cf1))
* compact EP1 2x2 readings and icon bulk-off ([#543](https://github.com/the-hcma/domesti-bot/issues/543)) ([6c3e1d2](https://github.com/the-hcma/domesti-bot/commit/6c3e1d2a8b3aa211be1597b6eae37bfaac39c345))
* compact EP1 Settings PSK and calibration boxes ([#581](https://github.com/the-hcma/domesti-bot/issues/581)) ([be0f361](https://github.com/the-hcma/domesti-bot/commit/be0f361f72a34c780b78788e8aa67777a1c5a09b))
* compact header occupancy and theme icon layout ([#576](https://github.com/the-hcma/domesti-bot/issues/576)) ([dfd04de](https://github.com/the-hcma/domesti-bot/commit/dfd04de7f1bcf91fba209c8b728ab21a667d9553))
* complete automations UI polish gaps from review ([#207](https://github.com/the-hcma/domesti-bot/issues/207)) ([0d51e53](https://github.com/the-hcma/domesti-bot/commit/0d51e53aaadcbf14aced4a179a01e628d37e3c52))
* consolidate SQLite schema sync and fix bootstrap race ([#386](https://github.com/the-hcma/domesti-bot/issues/386)) ([69eb142](https://github.com/the-hcma/domesti-bot/commit/69eb142cd6aee22837474bed7f169a372ddf1d9b))
* contain map tooltips and add Participants hover details ([#188](https://github.com/the-hcma/domesti-bot/issues/188)) ([268a643](https://github.com/the-hcma/domesti-bot/commit/268a643b771a650dcb3bfb1a2ddff27a1eca1161))
* demote static asset access logs including 404s to DEBUG ([#284](https://github.com/the-hcma/domesti-bot/issues/284)) ([ff8c06e](https://github.com/the-hcma/domesti-bot/commit/ff8c06e6862ad481105f0766fa8d4baf530112a3))
* **deps:** batch updates including CVE fixes ([#299](https://github.com/the-hcma/domesti-bot/issues/299)) ([c70d993](https://github.com/the-hcma/domesti-bot/commit/c70d9933d4c4cdc934d8023e402cc99fc6547fc9))
* **deps:** bump cryptography to 50.0.0 for CVE-2026-69247 ([#580](https://github.com/the-hcma/domesti-bot/issues/580)) ([e44351b](https://github.com/the-hcma/domesti-bot/commit/e44351b8ca7538515ec33da7d6b50677a7cd434b))
* **deps:** use python-kasa 0.11.0.1 from PyPI instead of the PR [#1692](https://github.com/the-hcma/domesti-bot/issues/1692) git pin ([#825](https://github.com/the-hcma/domesti-bot/issues/825)) ([7416c6b](https://github.com/the-hcma/domesti-bot/commit/7416c6ba076ce2a0e2e962730d10744bfe719356))
* edge-triggered automations status and roster display names ([#257](https://github.com/the-hcma/domesti-bot/issues/257)) ([cc4e9ad](https://github.com/the-hcma/domesti-bot/commit/cc4e9ad520c070fda32257709534e46c3f1c69af))
* emit geofence leave edges after history reconcile and poor GPS ([#344](https://github.com/the-hcma/domesti-bot/issues/344)) ([a5a349c](https://github.com/the-hcma/domesti-bot/commit/a5a349c0b711c606bfb35e68533bba7848c77df1))
* EP1 header readings-only and compact vertical stack ([#542](https://github.com/the-hcma/domesti-bot/issues/542)) ([b65a4c6](https://github.com/the-hcma/domesti-bot/commit/b65a4c6fce694e5ea43f50673e9e00357f608000))
* EP1 header strip climate-only and one-row phone layout ([#541](https://github.com/the-hcma/domesti-bot/issues/541)) ([0a60be5](https://github.com/the-hcma/domesti-bot/commit/0a60be54051694a0144f97319a1c9eca7280b141))
* evaluate dwell_satisfied once per dwell episode ([#438](https://github.com/the-hcma/domesti-bot/issues/438)) ([#439](https://github.com/the-hcma/domesti-bot/issues/439)) ([3f976e4](https://github.com/the-hcma/domesti-bot/commit/3f976e450bc0bc4e933f840deb297f5367118c81))
* fire geofence enter edge after sustained GPS inside streak ([#339](https://github.com/the-hcma/domesti-bot/issues/339)) ([644dcfb](https://github.com/the-hcma/domesti-bot/commit/644dcfb4f2aba85b6ea401359d51c1f0344a5e68))
* fire_once device-dwell debounce + device-change timing (millis) ([#705](https://github.com/the-hcma/domesti-bot/issues/705)) ([226e8ea](https://github.com/the-hcma/domesti-bot/commit/226e8eaeffd0213d60aeb1b08531ae515dea7dcc))
* gate geofence edge state on GPS accuracy ([#293](https://github.com/the-hcma/domesti-bot/issues/293)) ([28c6bc7](https://github.com/the-hcma/domesti-bot/commit/28c6bc75a402ac6b23f24fe2f35ecae0617cdb96))
* handle unreachable Vizio TVs in power state and turn-off ([#270](https://github.com/the-hcma/domesti-bot/issues/270)) ([0638e9d](https://github.com/the-hcma/domesti-bot/commit/0638e9d5f0d501618487d07170f87aec458dc6a4))
* hard-fail on invalid domesti-bot.config.json ([#144](https://github.com/the-hcma/domesti-bot/issues/144)) ([52ecad5](https://github.com/the-hcma/domesti-bot/commit/52ecad5365b8c845b8fa68fa20fb5d16b6ddba8d))
* harden daily CVE check against editable project and flakes ([#426](https://github.com/the-hcma/domesti-bot/issues/426)) ([34bb15c](https://github.com/the-hcma/domesti-bot/commit/34bb15cc25f40dabe942aead5b031d9466f75390))
* harden EP1 rediscover and add read-ep1 CLI ([#573](https://github.com/the-hcma/domesti-bot/issues/573)) ([c917eea](https://github.com/the-hcma/domesti-bot/commit/c917eea23d1578f785381d1b533dfb8bce68ab8f))
* harden My Tracks sync and tighten geofence tab layout ([#201](https://github.com/the-hcma/domesti-bot/issues/201)) ([2331ee7](https://github.com/the-hcma/domesti-bot/commit/2331ee7fa0bc435109e973558ef4e4471a080123))
* harden rule notification email dispatch and logging ([#338](https://github.com/the-hcma/domesti-bot/issues/338)) ([2a89ccf](https://github.com/the-hcma/domesti-bot/commit/2a89ccf458d430fa09e68b230fabfafe594dc696))
* harden XDG automation-rules follow-ups from CodeRabbit ([#631](https://github.com/the-hcma/domesti-bot/issues/631)) ([2bd6923](https://github.com/the-hcma/domesti-bot/commit/2bd69233a3a1c0e1957dc2375536b10c0f80610d))
* host participant map tooltips on shell to keep OSM tiles ([#219](https://github.com/the-hcma/domesti-bot/issues/219)) ([db0b87e](https://github.com/the-hcma/domesti-bot/commit/db0b87e42506517f8241082666bbe97e2ac2d294))
* ignore non-presence conditions in presence_user_ids_for_condition ([#665](https://github.com/the-hcma/domesti-bot/issues/665)) ([6263ee1](https://github.com/the-hcma/domesti-bot/commit/6263ee1ee92638f030b296b2f201f0c3fb98399b))
* improve KLAP recovery and keep Kasa tiles during rediscover (closes [#410](https://github.com/the-hcma/domesti-bot/issues/410)) ([#411](https://github.com/the-hcma/domesti-bot/issues/411)) ([dbd226d](https://github.com/the-hcma/domesti-bot/commit/dbd226d6664b5707af20d3c261fbc4132b4378a9))
* improve Vizio settings UX and hot-reload after pairing ([#269](https://github.com/the-hcma/domesti-bot/issues/269)) ([67ccd8c](https://github.com/the-hcma/domesti-bot/commit/67ccd8c29354bda2d653a57912aed9031333b698))
* include accuracy_m in presence location store logs ([#289](https://github.com/the-hcma/domesti-bot/issues/289)) ([e62374a](https://github.com/the-hcma/domesti-bot/commit/e62374a4feec9c8fb25ba8372ab7cd3223f28aa2))
* include EP1 reading compare facts in rule-fire emails ([#666](https://github.com/the-hcma/domesti-bot/issues/666)) ([8be9afa](https://github.com/the-hcma/domesti-bot/commit/8be9afac9df5f31f9bbdd96998a3eaa5cae42980))
* instant Broken tooltip and address PR 261 review feedback ([#264](https://github.com/the-hcma/domesti-bot/issues/264)) ([ee7e280](https://github.com/the-hcma/domesti-bot/commit/ee7e280b3cd3e70f42d0a1250a7b044dcfbbe14f))
* keep /v1/ui/state usable when Kasa fetch fails at boot ([#476](https://github.com/the-hcma/domesti-bot/issues/476)) ([ae0e735](https://github.com/the-hcma/domesti-bot/commit/ae0e7357071b8ef4b2f008a830947064c06eab87))
* keep ARP-visible devices on rediscover and mark them unresponsive ([#656](https://github.com/the-hcma/domesti-bot/issues/656)) ([7342b40](https://github.com/the-hcma/domesti-bot/commit/7342b4026baa094676e23326065fdd521d665c41))
* keep cached Vizio TVs on rediscover and fast offline bootstrap ([#278](https://github.com/the-hcma/domesti-bot/issues/278)) ([a800a41](https://github.com/the-hcma/domesti-bot/commit/a800a41ecdfa1f2a754ca1cf8ddcd8d97dbf569c))
* keep EP1 occupancy glyph visible and show header device identity ([#636](https://github.com/the-hcma/domesti-bot/issues/636)) ([e54650d](https://github.com/the-hcma/domesti-bot/commit/e54650d4102bf55a9a87308fe279e1312926ba2e))
* keep Sonos tiles from sticking on unknown state ([#505](https://github.com/the-hcma/domesti-bot/issues/505)) ([df5b09a](https://github.com/the-hcma/domesti-bot/commit/df5b09a49a0a0153578aed74a88588437fe33a3a))
* keep UI responsive during offline Vizio polls ([#302](https://github.com/the-hcma/domesti-bot/issues/302)) ([e97f0f2](https://github.com/the-hcma/domesti-bot/commit/e97f0f2f7857f2983a5a4d06e9534568f74eae77))
* log &lt;not applicable&gt; for missing location-request context ([#367](https://github.com/the-hcma/domesti-bot/issues/367)) ([607d552](https://github.com/the-hcma/domesti-bot/commit/607d55210f1f7abab8235bb6b787d6d20aff7c35))
* log and surface rule execution failures when notify fails ([#267](https://github.com/the-hcma/domesti-bot/issues/267)) ([d89d1a6](https://github.com/the-hcma/domesti-bot/commit/d89d1a6b774de22680cd7e58165f3c6254b20586))
* log transient device poll connect failures without tracebacks ([#286](https://github.com/the-hcma/domesti-bot/issues/286)) ([c534eae](https://github.com/the-hcma/domesti-bot/commit/c534eae842af21bf40de2b6d0530895c8ff2d838))
* Mail save/reset and instance link in test email ([#189](https://github.com/the-hcma/domesti-bot/issues/189)) ([8843f90](https://github.com/the-hcma/domesti-bot/commit/8843f90f1e46d8fa7c44345c71ee64bb691ed01e))
* make refresh-discovery authoritative and sync UI roster from cache ([#651](https://github.com/the-hcma/domesti-bot/issues/651)) ([e6d3c9d](https://github.com/the-hcma/domesti-bot/commit/e6d3c9dcade625aeca6041dbd3f3bc5889c9de25))
* name Chromecast and Google TV in the About tagline ([#659](https://github.com/the-hcma/domesti-bot/issues/659)) ([a1bf444](https://github.com/the-hcma/domesti-bot/commit/a1bf4445f0c8ae6bd2b843851e14401c3aa485a4))
* **on-deploy:** check web/node_modules before skipping deploy ([#124](https://github.com/the-hcma/domesti-bot/issues/124)) ([7d1d06b](https://github.com/the-hcma/domesti-bot/commit/7d1d06b01c0f8796e376239e3e0641b684586c79))
* **on-deploy:** stop false rebuilds from deploy-input mtimes ([#122](https://github.com/the-hcma/domesti-bot/issues/122)) ([0ea6382](https://github.com/the-hcma/domesti-bot/commit/0ea6382cdefa990029c132e35e6d6402d7ec4211))
* one-shot scheduled dwell rules per geofence presence episode ([#353](https://github.com/the-hcma/domesti-bot/issues/353)) ([51f3ba5](https://github.com/the-hcma/domesti-bot/commit/51f3ba5cf639f86882a8c26b58887010aafc6692))
* optimistic client reconnect with action buffering ([#427](https://github.com/the-hcma/domesti-bot/issues/427)) ([9df536c](https://github.com/the-hcma/domesti-bot/commit/9df536cab56a7ed038d0fca90001bb94bccf7598))
* paint the light/clear panel white and match EP1 hover to tiles ([#645](https://github.com/the-hcma/domesti-bot/issues/645)) ([ee66ca7](https://github.com/the-hcma/domesti-bot/commit/ee66ca7e15ae89a12dc90ef5500c9f14565a28c6))
* pass raw=True to patch_stdout so CLI ANSI colors render ([#652](https://github.com/the-hcma/domesti-bot/issues/652)) ([7e4a7dd](https://github.com/the-hcma/domesti-bot/commit/7e4a7dd0ca4491d97289c44702a7308beb693240))
* pin Kasa cache and rule email states after device actions ([#357](https://github.com/the-hcma/domesti-bot/issues/357)) ([a22483f](https://github.com/the-hcma/domesti-bot/commit/a22483f3f1dc249e5700859bd47a8e9d750d854e))
* polish My Tracks settings tab UX ([#212](https://github.com/the-hcma/domesti-bot/issues/212)) ([6305228](https://github.com/the-hcma/domesti-bot/commit/6305228332d8f41cab0610a94e476dee33d797da))
* polish my-tracks pairing UI and logging ([#210](https://github.com/the-hcma/domesti-bot/issues/210)) ([26c5d72](https://github.com/the-hcma/domesti-bot/commit/26c5d7222e0a38d80265b68221ca79e1a500e7dc))
* propagate shutdown through watchers and manager teardown ([#413](https://github.com/the-hcma/domesti-bot/issues/413)) ([3516351](https://github.com/the-hcma/domesti-bot/commit/351635147911e5fb43db303d378b811d56976921))
* render participant presence mini maps on Status and Participants tabs ([#184](https://github.com/the-hcma/domesti-bot/issues/184)) ([aad7234](https://github.com/the-hcma/domesti-bot/commit/aad723424d883ae3f1d0b4af920c409cc1d10cff))
* replace Enabled toggle with Broken badge and accept relay SMTP ([#261](https://github.com/the-hcma/domesti-bot/issues/261)) ([2529d4b](https://github.com/the-hcma/domesti-bot/commit/2529d4b78dd6703944114936da3ebcd0f22cccfd))
* require whole-second Kasa linger input ([#616](https://github.com/the-hcma/domesti-bot/issues/616)) ([8db09fa](https://github.com/the-hcma/domesti-bot/commit/8db09fa38a8c4a18e4248b105ae467da4f66e56d))
* restore EP1 ghost outline and bold high-contrast readings ([#646](https://github.com/the-hcma/domesti-bot/issues/646)) ([3a7b156](https://github.com/the-hcma/domesti-bot/commit/3a7b156ba6c1bc4c332199951ccd0334119d2d39))
* restore etc/systemd unit templates ([#305](https://github.com/the-hcma/domesti-bot/issues/305)) ([ddf9d51](https://github.com/the-hcma/domesti-bot/commit/ddf9d510d3127bdfb6e6db1db503a7d46f650af6))
* restore OSM tiles on Participants map and refresh My Tracks plan ([#217](https://github.com/the-hcma/domesti-bot/issues/217)) ([a83c446](https://github.com/the-hcma/domesti-bot/commit/a83c4465669a45b7270ae64a22746b2ec620dc99))
* restore PWA connected UI when LAN returns ([#435](https://github.com/the-hcma/domesti-bot/issues/435)) ([#436](https://github.com/the-hcma/domesti-bot/issues/436)) ([a7cd4de](https://github.com/the-hcma/domesti-bot/commit/a7cd4dedd72a28fec4a26a7e26f4498d08a5dad6))
* restore Vizio TVs from auth MAC when the discovery table is empty ([#658](https://github.com/the-hcma/domesti-bot/issues/658)) ([edc7b3e](https://github.com/the-hcma/domesti-bot/commit/edc7b3e8db2d6703e898a4fee8e35eef69b8536a))
* run stale location watchdog every 30 minutes ([#366](https://github.com/the-hcma/domesti-bot/issues/366)) ([39edd54](https://github.com/the-hcma/domesti-bot/commit/39edd54b52cfd8ffa36b29a7819f4f391d2ae781))
* schedule rule evaluation from webhook worker threads ([#373](https://github.com/the-hcma/domesti-bot/issues/373)) ([a9e649c](https://github.com/the-hcma/domesti-bot/commit/a9e649c3ce4579f6a46b0cfe9e3eb79164e481e4))
* **security:** compare API keys in constant time ([#779](https://github.com/the-hcma/domesti-bot/issues/779)) ([0b57b39](https://github.com/the-hcma/domesti-bot/commit/0b57b39c4adfa10439ebd880fee40b52390cef1c))
* **security:** keep the inline-script design prototype out of the served and packaged tree ([#812](https://github.com/the-hcma/domesti-bot/issues/812)) ([cb0cdce](https://github.com/the-hcma/domesti-bot/commit/cb0cdce2db838370e3067f4370eccb04ccb30cd7))
* **security:** stop echoing submitted connection codes and times in validation messages ([#814](https://github.com/the-hcma/domesti-bot/issues/814)) ([9cc411a](https://github.com/the-hcma/domesti-bot/commit/9cc411adee102080c848b88e7eda9de2beb8b225))
* show daylight card on Automations Conditions tab ([#422](https://github.com/the-hcma/domesti-bot/issues/422)) ([afdf8f3](https://github.com/the-hcma/domesti-bot/commit/afdf8f3048d7aae3d6a10296714e365ec0f0c23b))
* show device-properties hint on whole tile hover ([#491](https://github.com/the-hcma/domesti-bot/issues/491)) ([f7d1544](https://github.com/the-hcma/domesti-bot/commit/f7d15449a9c71163f14a31616be7cc09b47e0553))
* show Henrique and geofence labels on presence map tooltips ([#226](https://github.com/the-hcma/domesti-bot/issues/226)) ([a24c026](https://github.com/the-hcma/domesti-bot/commit/a24c026df18c27be1826e708c31aca01b3964697))
* show trigger device and millisecond reaction in rule-fire timing ([#707](https://github.com/the-hcma/domesti-bot/issues/707)) ([9cd2c52](https://github.com/the-hcma/domesti-bot/commit/9cd2c5232ee3be355f036c0aa4c2ee0054260ddf))
* show TV tile icons for Vizio instead of bulb fallback ([#280](https://github.com/the-hcma/domesti-bot/issues/280)) ([31232dd](https://github.com/the-hcma/domesti-bot/commit/31232ddde674af743a1e124ce66fa8d7d8a56fa4))
* skip timed-out Kasa hosts during cache reconnect ([#477](https://github.com/the-hcma/domesti-bot/issues/477)) ([5b5a997](https://github.com/the-hcma/domesti-bot/commit/5b5a9976db93d82a38fd82f2166be5a889faa442))
* skip Vizio power keypress when already on or off ([#395](https://github.com/the-hcma/domesti-bot/issues/395)) ([9160e59](https://github.com/the-hcma/domesti-bot/commit/9160e596809cb8e258e95a6504952a7ecf01c7aa))
* SQLite QueuePool and single writer thread ([#443](https://github.com/the-hcma/domesti-bot/issues/443)) ([#444](https://github.com/the-hcma/domesti-bot/issues/444)) ([f04e502](https://github.com/the-hcma/domesti-bot/commit/f04e502ed74dc8e1742092c7f6fc50616fbf5950))
* stack EP1 readings in one column and split °C/°F ([#545](https://github.com/the-hcma/domesti-bot/issues/545)) ([2dbccb9](https://github.com/the-hcma/domesti-bot/commit/2dbccb91210301fd558f38989d9bf23092f35c47))
* stop clipping participant map tooltips at map edges ([#218](https://github.com/the-hcma/domesti-bot/issues/218)) ([9ca4bf2](https://github.com/the-hcma/domesti-bot/commit/9ca4bf233b40e6744106326d547aea3e7d26ec18))
* stop relay key field stretching in My Tracks tab ([#213](https://github.com/the-hcma/domesti-bot/issues/213)) ([a1a72c3](https://github.com/the-hcma/domesti-bot/commit/a1a72c397fe39d51d3a372b1a37ae41521b7d87d))
* streamline My Tracks settings tab ([#211](https://github.com/the-hcma/domesti-bot/issues/211)) ([4b0f12a](https://github.com/the-hcma/domesti-bot/commit/4b0f12a8be49c2a8adfdf9744274239fc90fa68d))
* suppress stale health probes that falsely mark UI offline (closes [#407](https://github.com/the-hcma/domesti-bot/issues/407)) ([#408](https://github.com/the-hcma/domesti-bot/issues/408)) ([497d9ee](https://github.com/the-hcma/domesti-bot/commit/497d9ee1fefdb720d730b12711fbeac25ea80378))
* tag uvicorn startup/shutdown log lines as lifecycle ([#285](https://github.com/the-hcma/domesti-bot/issues/285)) ([ee1b6dd](https://github.com/the-hcma/domesti-bot/commit/ee1b6dd97334215044456b4089854393cb16fb5c))
* tighten EP1 tooltip and glyph contracts ([#638](https://github.com/the-hcma/domesti-bot/issues/638)) ([bb7c184](https://github.com/the-hcma/domesti-bot/commit/bb7c18413a5925b2a72df9c902a9f360290b8342))
* tighten Kasa motion Settings card layout ([#621](https://github.com/the-hcma/domesti-bot/issues/621)) ([6030d9e](https://github.com/the-hcma/domesti-bot/commit/6030d9ec21c54b80c7eb564043e61a36e6e939be))
* tighten Kasa Settings spacing and clarify motion knobs ([#612](https://github.com/the-hcma/domesti-bot/issues/612)) ([eeccd6f](https://github.com/the-hcma/domesti-bot/commit/eeccd6f1e5c302141fdcb7de5a6e422ae1738b7d))
* tighten logging format and demote HTTP access below INFO ([#215](https://github.com/the-hcma/domesti-bot/issues/215)) ([e12bf56](https://github.com/the-hcma/domesti-bot/commit/e12bf56876ce452cde8554cf061b47bbc6278561))
* treat home WiFi presence by SSID for mesh/repeaters ([#649](https://github.com/the-hcma/domesti-bot/issues/649)) ([6a2c34c](https://github.com/the-hcma/domesti-bot/commit/6a2c34c12442fecb6bd6fd3f45b3de3062eba3b0))
* treat landscape phones as compact layout ([#544](https://github.com/the-hcma/domesti-bot/issues/544)) ([fb01f50](https://github.com/the-hcma/domesti-bot/commit/fb01f50c39168ded057e88fae9a635d2a781c160))
* treat Vizio cast playback as on and preserve state on API errors ([#292](https://github.com/the-hcma/domesti-bot/issues/292)) ([759ae59](https://github.com/the-hcma/domesti-bot/commit/759ae59677524e2038839a7c3662ba5c3af84878))
* use map hit-testing for participant hover tooltips ([#220](https://github.com/the-hcma/domesti-bot/issues/220)) ([c4af2cf](https://github.com/the-hcma/domesti-bot/commit/c4af2cf36269221f2ac1c49f2682ab0b19fcc03f))
* use Name (mac) in rule condition skip logs ([#516](https://github.com/the-hcma/domesti-bot/issues/516)) ([cfd57c6](https://github.com/the-hcma/domesti-bot/commit/cfd57c6e28feb4f4d1ea403249f147da7631dda7))
* vacation anomaly labels and expected-mark window ([#569](https://github.com/the-hcma/domesti-bot/issues/569)) ([cf37b14](https://github.com/the-hcma/domesti-bot/commit/cf37b14c38c16282e0db1f793f34131b96cf1c2a))
* validate rule references and resolve roster user ids ([#258](https://github.com/the-hcma/domesti-bot/issues/258)) ([62ce539](https://github.com/the-hcma/domesti-bot/commit/62ce5395318bf71d302fe3efe2513c3542256647))
* wait for EP1 sensor refresh after calibration Apply ([#583](https://github.com/the-hcma/domesti-bot/issues/583)) ([fd9d55a](https://github.com/the-hcma/domesti-bot/commit/fd9d55adc8371f73d878c51026242aad47dec8ac))
* wake rule evaluator at next_evaluate_at ([#531](https://github.com/the-hcma/domesti-bot/issues/531)) ([#532](https://github.com/the-hcma/domesti-bot/issues/532)) ([6601c66](https://github.com/the-hcma/domesti-bot/commit/6601c6670b22a92e08484d0ec973c44a5346f466))
* **web:** address the browser verification findings from the settings hardening follow-ups ([#822](https://github.com/the-hcma/domesti-bot/issues/822)) ([3d211b4](https://github.com/the-hcma/domesti-bot/commit/3d211b4dbe4b60efc968d1b198d36c2dc4424ec9))
* **web:** polish Users household maps and checkbox updates ([#552](https://github.com/the-hcma/domesti-bot/issues/552)) ([c202644](https://github.com/the-hcma/domesti-bot/commit/c2026444ba21cd20baff56ec867a43ba56563df4))
* **web:** unique SSIDs and single Save on Users tab ([#553](https://github.com/the-hcma/domesti-bot/issues/553)) ([65496a0](https://github.com/the-hcma/domesti-bot/commit/65496a075458dbe096fe1bf5261f7e963abdcaea))
* widen participant map hover tooltips ([#191](https://github.com/the-hcma/domesti-bot/issues/191)) ([524c9eb](https://github.com/the-hcma/domesti-bot/commit/524c9eb1049c75768ed1518e6e2489b16b8e67ce))
* wire EP1 occupancy into device-dwell streak sync ([#682](https://github.com/the-hcma/domesti-bot/issues/682)) ([b3ab13a](https://github.com/the-hcma/domesti-bot/commit/b3ab13a0dea6d725c0f9bbb0dd1dbf9b712c7c03))
* WoL bootstrap probe for Vizio and default unreachable polls to off ([#294](https://github.com/the-hcma/domesti-bot/issues/294)) ([bd41bbd](https://github.com/the-hcma/domesti-bot/commit/bd41bbd45d26cacc6a4ad2393946f3b90dd2e15d))


### Documentation

* add a manual browser verification checklist ([#815](https://github.com/the-hcma/domesti-bot/issues/815)) ([275b647](https://github.com/the-hcma/domesti-bot/commit/275b647a8e1d289930f08f4c127cdac6fce79089))
* add away-pause-media example and refresh rule plan ([#324](https://github.com/the-hcma/domesti-bot/issues/324)) ([34becc3](https://github.com/the-hcma/domesti-bot/commit/34becc35f298f70378edaaa57e5c5bbfcf246504))
* add evening lights-off scheduled example rule ([#310](https://github.com/the-hcma/domesti-bot/issues/310)) ([7dcc68e](https://github.com/the-hcma/domesti-bot/commit/7dcc68eb8e1cb76a51fe90e30693f2ca4706e892))
* add my-tracks integration plan for domesti-bot ([#208](https://github.com/the-hcma/domesti-bot/issues/208)) ([0480b51](https://github.com/the-hcma/domesti-bot/commit/0480b518ffb1c9f4189168ca276dc54bd19a9018))
* adopt org lexicographic code-organization Cursor rule ([#627](https://github.com/the-hcma/domesti-bot/issues/627)) ([7d49f1a](https://github.com/the-hcma/domesti-bot/commit/7d49f1a5f682b3936772a478746c19348ace6436))
* **agents:** tell agents to load .cursor/rules/*.mdc at session start ([#710](https://github.com/the-hcma/domesti-bot/issues/710)) ([af98f0f](https://github.com/the-hcma/domesti-bot/commit/af98f0f40a89b5698745386e531b843196c8f888))
* Android iBeacon TX research for EP1 BLE proximity ([#528](https://github.com/the-hcma/domesti-bot/issues/528)) ([#589](https://github.com/the-hcma/domesti-bot/issues/589)) ([864bf2f](https://github.com/the-hcma/domesti-bot/commit/864bf2f8557869764d53f2ef56ae6170d6970925))
* clarify Dependabot version cooldown vs early security updates ([#169](https://github.com/the-hcma/domesti-bot/issues/169)) ([b30f25e](https://github.com/the-hcma/domesti-bot/commit/b30f25e248f141cc626e3126514ed2db44ead269))
* clarify Kasa motion tuning numeric knob directions ([#680](https://github.com/the-hcma/domesti-bot/issues/680)) ([793bfcd](https://github.com/the-hcma/domesti-bot/commit/793bfcd72b17a851b6a416644fd1ea7f397deea2))
* close reading-wake contract for [#670](https://github.com/the-hcma/domesti-bot/issues/670) ([#674](https://github.com/the-hcma/domesti-bot/issues/674)) ([8e4345a](https://github.com/the-hcma/domesti-bot/commit/8e4345a902a48f844024a0f6e439fd68c95627f1))
* Cursor rule for streamed device transition logging ([#700](https://github.com/the-hcma/domesti-bot/issues/700)) ([48872ab](https://github.com/the-hcma/domesti-bot/commit/48872ab1ad6252083ae41becc3756bffda107d07))
* design one relay credential per direction with hash-only verifiers ([#787](https://github.com/the-hcma/domesti-bot/issues/787)) ([69386af](https://github.com/the-hcma/domesti-bot/commit/69386af50c9eb01cc407ffa663e4f5e918aba609))
* design scoped API keys (read, control, admin) ([#802](https://github.com/the-hcma/domesti-bot/issues/802)) ([1dcf0ea](https://github.com/the-hcma/domesti-bot/commit/1dcf0ea6d3019766b3d8938e7745b2676ebfcadf))
* document CVE exceptions for 10-day release age policy ([bb73119](https://github.com/the-hcma/domesti-bot/commit/bb7311931da12d3765503e26e1483ee28ff91c89))
* finish user/location nomenclature in planning docs ([#245](https://github.com/the-hcma/domesti-bot/issues/245)) ([235da07](https://github.com/the-hcma/domesti-bot/commit/235da07cc4da7c8ea646625220783d858ffb2f79))
* forbid agent writes on main worktree ([#171](https://github.com/the-hcma/domesti-bot/issues/171)) ([950ade5](https://github.com/the-hcma/domesti-bot/commit/950ade5809961910baafe73226f615d2d2a13928))
* geofence persisted state vs location-history pruning ([#318](https://github.com/the-hcma/domesti-bot/issues/318)) ([f22ebae](https://github.com/the-hcma/domesti-bot/commit/f22ebae04c98fc64a7d8f9a334703ec77c122c47))
* modernize user-facing documentation ([#313](https://github.com/the-hcma/domesti-bot/issues/313)) ([b71c8c4](https://github.com/the-hcma/domesti-bot/commit/b71c8c446ca0fe97c039c265df8a52c9fe685bfd))
* plan scheduled rules, dwell, and device-state conditions ([#291](https://github.com/the-hcma/domesti-bot/issues/291)) ([499d82f](https://github.com/the-hcma/domesti-bot/commit/499d82f024ad2cdafa60dc61f6d744b9c48a4652))
* record EP1 BLE native API spike findings ([#519](https://github.com/the-hcma/domesti-bot/issues/519)) ([#588](https://github.com/the-hcma/domesti-bot/issues/588)) ([d07f2f7](https://github.com/the-hcma/domesti-bot/commit/d07f2f778588795846ededaf71ed3ac53f6d69d4))
* reflow the README to one line per paragraph and document the key and CORS variables ([#818](https://github.com/the-hcma/domesti-bot/issues/818)) ([df95abb](https://github.com/the-hcma/domesti-bot/commit/df95abba3e9d8a378f743d3729e0da4917269212))
* refresh local github-api-throttle summary to match canonical ([#768](https://github.com/the-hcma/domesti-bot/issues/768)) ([23eb399](https://github.com/the-hcma/domesti-bot/commit/23eb399a26ecbd09d96ca6a4510a63c8505c05ee))
* require Name (mac) for human-visible devices ([#517](https://github.com/the-hcma/domesti-bot/issues/517)) ([c84aa89](https://github.com/the-hcma/domesti-bot/commit/c84aa8970a7a29752e299f2e96db25155822e6b2))
* require squash merge for Release Please changelog ([#120](https://github.com/the-hcma/domesti-bot/issues/120)) ([d74a3fd](https://github.com/the-hcma/domesti-bot/commit/d74a3fd64dd8eb02c5c6de4469f831ac169d0d9e))
* retire python-sorted-methods in favor of org lex rule ([#628](https://github.com/the-hcma/domesti-bot/issues/628)) ([2dce4f9](https://github.com/the-hcma/domesti-bot/commit/2dce4f993a930f03004aa77501867befafdaab0c))
* rule engine plan — UI-first mocks, my-tracks sunset, geofence map ([#172](https://github.com/the-hcma/domesti-bot/issues/172)) ([80ef480](https://github.com/the-hcma/domesti-bot/commit/80ef4807179b2a5ddfd4f8cd258238b616648627))
* rule engine plan for inspector, asyncio, and TS removal ([#225](https://github.com/the-hcma/domesti-bot/issues/225)) ([96faa0a](https://github.com/the-hcma/domesti-bot/commit/96faa0aa31f3c989107f885327647cb9459be36d))
* **rules:** adopt github-api-throttle rule; route agent gh calls through scripts/gh-api (repository-helpers[#608](https://github.com/the-hcma/domesti-bot/issues/608)) ([#731](https://github.com/the-hcma/domesti-bot/issues/731)) ([48e6814](https://github.com/the-hcma/domesti-bot/commit/48e6814b2582801b4ce42de8b10d790fc8c6cd5d))
* shrink README mobile UI screenshot ([99e6172](https://github.com/the-hcma/domesti-bot/commit/99e617251c7a4b64cb8855347f50f44a0cdb5b4f))
* simplify release-age policy to cutover-only grandfather ([5a26fc1](https://github.com/the-hcma/domesti-bot/commit/5a26fc1744bf2ea3e41af7bfa420be5d29fe006c))
* simplify release-age policy to cutover-only grandfather ([fac28fb](https://github.com/the-hcma/domesti-bot/commit/fac28fb194b8af0f860e34d7e2dfc53b84d949d9))
* spell out public-then-private lexicographic sort rule ([#384](https://github.com/the-hcma/domesti-bot/issues/384)) ([89ed697](https://github.com/the-hcma/domesti-bot/commit/89ed697bb9024ed38c3a498e2aeff067dc75d750))
* sync Phase 2a plan; remove while_true trigger ([#312](https://github.com/the-hcma/domesti-bot/issues/312)) ([86b1ff4](https://github.com/the-hcma/domesti-bot/commit/86b1ff4323a0cfc2aa84eb86e1c030834821caab))
* sync unwrapped agent rule templates from repository-helpers ([#771](https://github.com/the-hcma/domesti-bot/issues/771)) ([6db005e](https://github.com/the-hcma/domesti-bot/commit/6db005e95b43298e0136be8b896b3b75109e965f))
* user/location nomenclature in planning docs ([#237](https://github.com/the-hcma/domesti-bot/issues/237)) ([8293cf4](https://github.com/the-hcma/domesti-bot/commit/8293cf449f563d1d68894893df4747fec83f2769))

## [1.15.0](https://github.com/the-hcma/domesti-bot/compare/v1.14.0...v1.15.0) (2026-07-08)


### Features

* unified body-less POST /v1/ui/devices/{family_id}/{device_id}/toggle ([#431](https://github.com/the-hcma/domesti-bot/issues/431)) ([5842d60](https://github.com/the-hcma/domesti-bot/commit/5842d6043b81610a3f1590875b89d19731ae3bac))


### Bug Fixes

* harden daily CVE check against editable project and flakes ([#426](https://github.com/the-hcma/domesti-bot/issues/426)) ([34bb15c](https://github.com/the-hcma/domesti-bot/commit/34bb15cc25f40dabe942aead5b031d9466f75390))
* optimistic client reconnect with action buffering ([#427](https://github.com/the-hcma/domesti-bot/issues/427)) ([9df536c](https://github.com/the-hcma/domesti-bot/commit/9df536cab56a7ed038d0fca90001bb94bccf7598))
* show daylight card on Automations Conditions tab ([#422](https://github.com/the-hcma/domesti-bot/issues/422)) ([afdf8f3](https://github.com/the-hcma/domesti-bot/commit/afdf8f3048d7aae3d6a10296714e365ec0f0c23b))

## [1.14.0](https://github.com/the-hcma/domesti-bot/compare/v1.13.0...v1.14.0) (2026-07-07)


### Features

* add daylight astronomical rule condition ([#421](https://github.com/the-hcma/domesti-bot/issues/421)) ([ea43e55](https://github.com/the-hcma/domesti-bot/commit/ea43e55184383793452857ebd4902be2f3fff919))
* human-friendly ui-action log messages ([#420](https://github.com/the-hcma/domesti-bot/issues/420)) ([1bdeef4](https://github.com/the-hcma/domesti-bot/commit/1bdeef4408de656e02f07dc0fba0d26d666217d0))
* log UI device actions and tighten offline detection ([#414](https://github.com/the-hcma/domesti-bot/issues/414)) ([7f2de37](https://github.com/the-hcma/domesti-bot/commit/7f2de37258a2cf35e3a5209312a729cf5533f597))
* poll devices concurrently within each state watcher family ([#416](https://github.com/the-hcma/domesti-bot/issues/416)) ([f238c48](https://github.com/the-hcma/domesti-bot/commit/f238c48095a38dd85c1366d927042224fa0f1595))


### Bug Fixes

* improve KLAP recovery and keep Kasa tiles during rediscover (closes [#410](https://github.com/the-hcma/domesti-bot/issues/410)) ([#411](https://github.com/the-hcma/domesti-bot/issues/411)) ([dbd226d](https://github.com/the-hcma/domesti-bot/commit/dbd226d6664b5707af20d3c261fbc4132b4378a9))
* propagate shutdown through watchers and manager teardown ([#413](https://github.com/the-hcma/domesti-bot/issues/413)) ([3516351](https://github.com/the-hcma/domesti-bot/commit/351635147911e5fb43db303d378b811d56976921))
* suppress stale health probes that falsely mark UI offline (closes [#407](https://github.com/the-hcma/domesti-bot/issues/407)) ([#408](https://github.com/the-hcma/domesti-bot/issues/408)) ([497d9ee](https://github.com/the-hcma/domesti-bot/commit/497d9ee1fefdb720d730b12711fbeac25ea80378))

## [1.13.0](https://github.com/the-hcma/domesti-bot/compare/v1.12.0...v1.13.0) (2026-07-06)


### Features

* Kasa KLAP credentials in Settings and encrypted CLI ([#397](https://github.com/the-hcma/domesti-bot/issues/397)) ([3526b46](https://github.com/the-hcma/domesti-bot/commit/3526b46fef1debd4193f38a0fa97ef896c3f1651))
* reveal stored Kasa password in Settings (closes [#400](https://github.com/the-hcma/domesti-bot/issues/400)) ([#405](https://github.com/the-hcma/domesti-bot/issues/405)) ([d6f35a2](https://github.com/the-hcma/domesti-bot/commit/d6f35a2eaa261c4c286d41b7f54fbe6372daf15e))
* Test button on Settings auth cards ([#402](https://github.com/the-hcma/domesti-bot/issues/402)) ([7f42636](https://github.com/the-hcma/domesti-bot/commit/7f42636dccbf19514281a379297dda5785f7725d))

## [1.12.0](https://github.com/the-hcma/domesti-bot/compare/v1.11.0...v1.12.0) (2026-07-03)


### Features

* arm dwell rules on time-window eligibility ([#394](https://github.com/the-hcma/domesti-bot/issues/394)) ([876c9b7](https://github.com/the-hcma/domesti-bot/commit/876c9b77eb3b46238ef1bff46dc2f714f36424a8))
* device-state rule trigger (closes [#388](https://github.com/the-hcma/domesti-bot/issues/388)) ([#389](https://github.com/the-hcma/domesti-bot/issues/389)) ([c05e3b1](https://github.com/the-hcma/domesti-bot/commit/c05e3b161155912728c9baf88f43cd654d860990))
* dwell_satisfied trigger with curated dwell watches ([#391](https://github.com/the-hcma/domesti-bot/issues/391)) ([4d8eaf1](https://github.com/the-hcma/domesti-bot/commit/4d8eaf154c905a5efd1a5a26cdc8b6aac40a50cd))


### Bug Fixes

* consolidate SQLite schema sync and fix bootstrap race ([#386](https://github.com/the-hcma/domesti-bot/issues/386)) ([69eb142](https://github.com/the-hcma/domesti-bot/commit/69eb142cd6aee22837474bed7f169a372ddf1d9b))
* skip Vizio power keypress when already on or off ([#395](https://github.com/the-hcma/domesti-bot/issues/395)) ([9160e59](https://github.com/the-hcma/domesti-bot/commit/9160e596809cb8e258e95a6504952a7ecf01c7aa))


### Documentation

* spell out public-then-private lexicographic sort rule ([#384](https://github.com/the-hcma/domesti-bot/issues/384)) ([89ed697](https://github.com/the-hcma/domesti-bot/commit/89ed697bb9024ed38c3a498e2aeff067dc75d750))

## [1.11.0](https://github.com/the-hcma/domesti-bot/compare/v1.10.0...v1.11.0) (2026-07-02)


### Features

* evaluate evening-interior rule at window arm and on arrival ([#379](https://github.com/the-hcma/domesti-bot/issues/379)) ([#380](https://github.com/the-hcma/domesti-bot/issues/380)) ([940c278](https://github.com/the-hcma/domesti-bot/commit/940c278d157e91937246ac70ce31280f3f74d076))

## [1.10.0](https://github.com/the-hcma/domesti-bot/compare/v1.9.0...v1.10.0) (2026-07-01)


### Features

* evening interior lights on geofence enter with daily cap ([#375](https://github.com/the-hcma/domesti-bot/issues/375)) ([9d24028](https://github.com/the-hcma/domesti-bot/commit/9d24028ec484cf697c832d536663a4c42fc8a9fe))
* proactive location monitoring — stale watchdog + geofence approach mode ([#363](https://github.com/the-hcma/domesti-bot/issues/363)) ([073642b](https://github.com/the-hcma/domesti-bot/commit/073642be1a0d96b350ad510f28eac5421f6e92db))
* separate fix_at from reported_at for presence locations ([#371](https://github.com/the-hcma/domesti-bot/issues/371)) ([727bfa8](https://github.com/the-hcma/domesti-bot/commit/727bfa8c479034057b2c5ca0115cd663dea82933))
* windowed astronomical repeat schedule for evening interior lights ([#364](https://github.com/the-hcma/domesti-bot/issues/364)) ([c8ee721](https://github.com/the-hcma/domesti-bot/commit/c8ee7211049ba4184d2f387a6f7f9b92b297a5b9))


### Bug Fixes

* log &lt;not applicable&gt; for missing location-request context ([#367](https://github.com/the-hcma/domesti-bot/issues/367)) ([607d552](https://github.com/the-hcma/domesti-bot/commit/607d55210f1f7abab8235bb6b787d6d20aff7c35))
* run stale location watchdog every 30 minutes ([#366](https://github.com/the-hcma/domesti-bot/issues/366)) ([39edd54](https://github.com/the-hcma/domesti-bot/commit/39edd54b52cfd8ffa36b29a7819f4f391d2ae781))
* schedule rule evaluation from webhook worker threads ([#373](https://github.com/the-hcma/domesti-bot/issues/373)) ([a9e649c](https://github.com/the-hcma/domesti-bot/commit/a9e649c3ce4579f6a46b0cfe9e3eb79164e481e4))

## [1.9.0](https://github.com/the-hcma/domesti-bot/compare/v1.8.0...v1.9.0) (2026-06-29)


### Features

* on-demand location requests via my-tracks for geofence accuracy ([#361](https://github.com/the-hcma/domesti-bot/issues/361)) ([e0353d9](https://github.com/the-hcma/domesti-bot/commit/e0353d94284d1f7539595a18715a703f27bec609))
* simplify rule email device action summary ([#359](https://github.com/the-hcma/domesti-bot/issues/359)) ([4d96d71](https://github.com/the-hcma/domesti-bot/commit/4d96d71658ea8ac679b55bbb813473632fe996dc))

## [1.8.0](https://github.com/the-hcma/domesti-bot/compare/v1.7.0...v1.8.0) (2026-06-28)


### Features

* improve rule notification emails with device state and deep links ([#354](https://github.com/the-hcma/domesti-bot/issues/354)) ([7e6a586](https://github.com/the-hcma/domesti-bot/commit/7e6a58636763ae5fe66c5ddfd33ab4f1b82ac9cc))
* ingest location metadata, home WiFi roster, and BSSID presence ([#351](https://github.com/the-hcma/domesti-bot/issues/351)) ([564ed64](https://github.com/the-hcma/domesti-bot/commit/564ed640bc7f5ea8ef712f77aef46a7cf1c48425))
* schedule astronomical rules via daily materialized cron ([#358](https://github.com/the-hcma/domesti-bot/issues/358)) ([dc3751e](https://github.com/the-hcma/domesti-bot/commit/dc3751e86fecdf842286d48956b5137d6a0e218d))
* trust dwell timers with 10-minute location walkback ([#350](https://github.com/the-hcma/domesti-bot/issues/350)) ([430478d](https://github.com/the-hcma/domesti-bot/commit/430478d2ea71d1aeaf9f8dd14b68b7a45ac33567))


### Bug Fixes

* **ci:** key CI concurrency on head SHA ([#346](https://github.com/the-hcma/domesti-bot/issues/346)) ([2ada203](https://github.com/the-hcma/domesti-bot/commit/2ada203650e15ae48921b5a8f61d4a8278193efb))
* one-shot scheduled dwell rules per geofence presence episode ([#353](https://github.com/the-hcma/domesti-bot/issues/353)) ([51f3ba5](https://github.com/the-hcma/domesti-bot/commit/51f3ba5cf639f86882a8c26b58887010aafc6692))
* pin Kasa cache and rule email states after device actions ([#357](https://github.com/the-hcma/domesti-bot/issues/357)) ([a22483f](https://github.com/the-hcma/domesti-bot/commit/a22483f3f1dc249e5700859bd47a8e9d750d854e))

## [1.7.0](https://github.com/the-hcma/domesti-bot/compare/v1.6.0...v1.7.0) (2026-06-24)


### Features

* add devices_any_off rule condition ([#336](https://github.com/the-hcma/domesti-bot/issues/336)) ([d2331ab](https://github.com/the-hcma/domesti-bot/commit/d2331abd62845bbae727f6652b850c019c93f0f5))
* show dismissible SMTP failure banner in web UI ([#341](https://github.com/the-hcma/domesti-bot/issues/341)) ([3c90faa](https://github.com/the-hcma/domesti-bot/commit/3c90faa8997ec49d39a4a348df8900db13536e03))
* treat unresponsive off actions as probable successes ([#340](https://github.com/the-hcma/domesti-bot/issues/340)) ([ffa8931](https://github.com/the-hcma/domesti-bot/commit/ffa893159be00bdc079265ec3dc9dbffec34780d))


### Bug Fixes

* emit geofence leave edges after history reconcile and poor GPS ([#344](https://github.com/the-hcma/domesti-bot/issues/344)) ([a5a349c](https://github.com/the-hcma/domesti-bot/commit/a5a349c0b711c606bfb35e68533bba7848c77df1))
* fire geofence enter edge after sustained GPS inside streak ([#339](https://github.com/the-hcma/domesti-bot/issues/339)) ([644dcfb](https://github.com/the-hcma/domesti-bot/commit/644dcfb4f2aba85b6ea401359d51c1f0344a5e68))
* harden rule notification email dispatch and logging ([#338](https://github.com/the-hcma/domesti-bot/issues/338)) ([2a89ccf](https://github.com/the-hcma/domesti-bot/commit/2a89ccf458d430fa09e68b230fabfafe594dc696))

## [1.6.0](https://github.com/the-hcma/domesti-bot/compare/v1.5.0...v1.6.0) (2026-06-23)


### Features

* away shutdown rules, outside dwell, and multi-email notify ([#334](https://github.com/the-hcma/domesti-bot/issues/334)) ([57c5fe9](https://github.com/the-hcma/domesti-bot/commit/57c5fe902655cb8a91e9c4e87f8b2315ead4fec6))

## [1.5.0](https://github.com/the-hcma/domesti-bot/compare/v1.4.0...v1.5.0) (2026-06-23)


### Features

* WiFi dwell presence, history backfill, and 10m scheduled eval ([#332](https://github.com/the-hcma/domesti-bot/issues/332)) ([35e005b](https://github.com/the-hcma/domesti-bot/commit/35e005b068e8169e88eaef6c440bd1fe1dd5d93d))

## [1.4.0](https://github.com/the-hcma/domesti-bot/compare/v1.3.0...v1.4.0) (2026-06-21)


### Features

* presence conn type, accuracy edge gate, and low-accuracy WiFi home ([#327](https://github.com/the-hcma/domesti-bot/issues/327)) ([8b99b5c](https://github.com/the-hcma/domesti-bot/commit/8b99b5c4de31e347a2885acfc16da575a4ce15d2))


### Documentation

* add away-pause-media example and refresh rule plan ([#324](https://github.com/the-hcma/domesti-bot/issues/324)) ([34becc3](https://github.com/the-hcma/domesti-bot/commit/34becc35f298f70378edaaa57e5c5bbfcf246504))

## [1.3.0](https://github.com/the-hcma/domesti-bot/compare/v1.2.1...v1.3.0) (2026-06-20)


### Features

* extend rule device conditions to Sonos and Vizio ([#322](https://github.com/the-hcma/domesti-bot/issues/322)) ([65d46f4](https://github.com/the-hcma/domesti-bot/commit/65d46f48128c56309000773d54582d29d87bebca))

## [1.2.1](https://github.com/the-hcma/domesti-bot/compare/v1.2.0...v1.2.1) (2026-06-20)


### Bug Fixes

* **ci:** verify PyPI release via version JSON API ([#321](https://github.com/the-hcma/domesti-bot/issues/321)) ([9fb8ec3](https://github.com/the-hcma/domesti-bot/commit/9fb8ec3d484ab4bff3a99a55e889ad60a14b5f82))


### Documentation

* geofence persisted state vs location-history pruning ([#318](https://github.com/the-hcma/domesti-bot/issues/318)) ([f22ebae](https://github.com/the-hcma/domesti-bot/commit/f22ebae04c98fc64a7d8f9a334703ec77c122c47))

## [1.2.0](https://github.com/the-hcma/domesti-bot/compare/v1.1.0...v1.2.0) (2026-06-19)


### Features

* persist geofence transition state across restarts ([#317](https://github.com/the-hcma/domesti-bot/issues/317)) ([85af553](https://github.com/the-hcma/domesti-bot/commit/85af55376e2f09107c0edc5fe4ed65438b749aff))
* seed geofence dwell state from location history on restart ([#316](https://github.com/the-hcma/domesti-bot/issues/316)) ([43f87ce](https://github.com/the-hcma/domesti-bot/commit/43f87ce9bec6fdbd3aa8051b90a40c518bd9c27e))


### Documentation

* modernize user-facing documentation ([#313](https://github.com/the-hcma/domesti-bot/issues/313)) ([b71c8c4](https://github.com/the-hcma/domesti-bot/commit/b71c8c446ca0fe97c039c265df8a52c9fe685bfd))

## [1.1.0](https://github.com/the-hcma/domesti-bot/compare/v1.0.1...v1.1.0) (2026-06-19)


### Features

* add device-state rule conditions ([#309](https://github.com/the-hcma/domesti-bot/issues/309)) ([f001abd](https://github.com/the-hcma/domesti-bot/commit/f001abd96b0dae5900b258286d6d9bdaea44ec37))
* add diagnostic logging for rule evaluation skips and fires ([#283](https://github.com/the-hcma/domesti-bot/issues/283)) ([df276b4](https://github.com/the-hcma/domesti-bot/commit/df276b4d651263855331816b06e736673b287d59))
* add file-backed automation rules bundle and evaluator plan ([#221](https://github.com/the-hcma/domesti-bot/issues/221)) ([5875ee4](https://github.com/the-hcma/domesti-bot/commit/5875ee48c5102c083b74977e6076e3d4a06184c2))
* add fire_once_per_local_day for scheduled rules ([#311](https://github.com/the-hcma/domesti-bot/issues/311)) ([42fbd12](https://github.com/the-hcma/domesti-bot/commit/42fbd12cb7122ef1cc411b104d2ce5f215cb5bde))
* add geofence inside dwell condition for rules ([#307](https://github.com/the-hcma/domesti-bot/issues/307)) ([c9525fe](https://github.com/the-hcma/domesti-bot/commit/c9525fe1d26227bd94d4ee69120361b8ed56acf3))
* add participant map legend, colors, and live location polling ([#216](https://github.com/the-hcma/domesti-bot/issues/216)) ([5e83925](https://github.com/the-hcma/domesti-bot/commit/5e8392574d9a9b2cb3504c565084c0369aabdbf2))
* add scheduled cron rule trigger ([#308](https://github.com/the-hcma/domesti-bot/issues/308)) ([088feb1](https://github.com/the-hcma/domesti-bot/commit/088feb1b5bcc74ad3396c62ef036e0cd226e7d51))
* add shared toast and confirm dialog helpers ([#203](https://github.com/the-hcma/domesti-bot/issues/203)) ([2c74d46](https://github.com/the-hcma/domesti-bot/commit/2c74d4615c0a5b8be11dd987a902cd60aded9ea8))
* add Vizio SmartCast TV support ([#268](https://github.com/the-hcma/domesti-bot/issues/268)) ([cf9b874](https://github.com/the-hcma/domesti-bot/commit/cf9b874fe439bf50074a9ecb21873dd745a80e08))
* add vizio-set-mac REPL command ([#273](https://github.com/the-hcma/domesti-bot/issues/273)) ([624113a](https://github.com/the-hcma/domesti-bot/commit/624113a1df058233fb89a9812e76b7e96f0c5e08))
* add wait-for-copilot-review script and ship loop rule ([#303](https://github.com/the-hcma/domesti-bot/issues/303)) ([df9bddb](https://github.com/the-hcma/domesti-bot/commit/df9bddb79ac24ba7bffa9646d397a6fb39f708de))
* Automations hub — mail tab, notify email, fixed dialog ([#181](https://github.com/the-hcma/domesti-bot/issues/181)) ([c23d79e](https://github.com/the-hcma/domesti-bot/commit/c23d79eac23fe546b18d3aae3cce158f8e1cae74))
* Automations hub v2 — Rules tab, mail domain, my-tracks participants ([#182](https://github.com/the-hcma/domesti-bot/issues/182)) ([a01f755](https://github.com/the-hcma/domesti-bot/commit/a01f755fe201510a8599cd29256d5238248e4751))
* compact mail settings form with paired fields ([#195](https://github.com/the-hcma/domesti-bot/issues/195)) ([93245ec](https://github.com/the-hcma/domesti-bot/commit/93245ec48e3fa545bdd7b516241293cf8d988a58))
* conditions windows, rule ids, and My Tracks sync settings ([#192](https://github.com/the-hcma/domesti-bot/issues/192)) ([f77a398](https://github.com/the-hcma/domesti-bot/commit/f77a3981211224ef805516e6fffd43b80ac50a22))
* defer geofence edge rules when GPS accuracy is poor ([#290](https://github.com/the-hcma/domesti-bot/issues/290)) ([8267591](https://github.com/the-hcma/domesti-bot/commit/826759147405cf9644e47f48b1dc2e6527109af1))
* desktop Rules hub UI with mock data source ([#175](https://github.com/the-hcma/domesti-bot/issues/175)) ([c73b4ee](https://github.com/the-hcma/domesti-bot/commit/c73b4ee8c135e68095b829057a3954575aec1969))
* dispatch automation rule device actions and notifications ([#248](https://github.com/the-hcma/domesti-bot/issues/248)) ([ef26aea](https://github.com/the-hcma/domesti-bot/commit/ef26aea9460e07961c42dfc2e16135951553e1a4))
* human-readable rule cards with top enable toggle ([#200](https://github.com/the-hcma/domesti-bot/issues/200)) ([e42a201](https://github.com/the-hcma/domesti-bot/commit/e42a2011c8a468d7715555c16d7e8040097e93b4))
* improve My Tracks sync UI and participant locations ([#202](https://github.com/the-hcma/domesti-bot/issues/202)) ([e52a116](https://github.com/the-hcma/domesti-bot/commit/e52a116ebcad89afa2d24b10f30afc53e35c79a7))
* Leaflet geofence map editor in Rules hub ([#176](https://github.com/the-hcma/domesti-bot/issues/176)) ([dbe24e0](https://github.com/the-hcma/domesti-bot/commit/dbe24e0a5fc54413fbe6a7664f4988e5cbb3c523))
* link Conditions sunset/sunrise home location to geofence ([#186](https://github.com/the-hcma/domesti-bot/issues/186)) ([c0d7d57](https://github.com/the-hcma/domesti-bot/commit/c0d7d575d82436d540a9e255d0fa03cae4edf37e))
* live My Tracks sync via generic admin export routes ([#197](https://github.com/the-hcma/domesti-bot/issues/197)) ([d541675](https://github.com/the-hcma/domesti-bot/commit/d541675dff7a9e4f0cfc3f2b0720dc53505fab91))
* my-tracks pairing, location webhooks, and history retention ([#209](https://github.com/the-hcma/domesti-bot/issues/209)) ([0de44d9](https://github.com/the-hcma/domesti-bot/commit/0de44d98e3f1673398c69d220913fa6e85d30fa5))
* operational SMTP settings API and Mail tab wire-up ([#183](https://github.com/the-hcma/domesti-bot/issues/183)) ([549527a](https://github.com/the-hcma/domesti-bot/commit/549527aa15b980f17ee1cc56f8a61bd948604706))
* persist rule last-fired status and debounce geofence re-entry ([#282](https://github.com/the-hcma/domesti-bot/issues/282)) ([ec075c0](https://github.com/the-hcma/domesti-bot/commit/ec075c072008aebf8a4f24155d531871b62f800a))
* polish automations UI layout, toasts, and rule editor ([#204](https://github.com/the-hcma/domesti-bot/issues/204)) ([848c1cf](https://github.com/the-hcma/domesti-bot/commit/848c1cfab1e3396ae9b6ce3ae183b0803a595754))
* read-only automation rule inspector in Automations UI ([#227](https://github.com/the-hcma/domesti-bot/issues/227)) ([84db43e](https://github.com/the-hcma/domesti-bot/commit/84db43ef9e16b57b4dc30f0827d62563142eb4dd))
* refine Rules hub UX — menu, status drill-down, device actions ([#179](https://github.com/the-hcma/domesti-bot/issues/179)) ([e4599e2](https://github.com/the-hcma/domesti-bot/commit/e4599e23b781380ab34675a6053d1bf2baa84649))
* rule evaluator on location ingest with server runtime singleton ([#249](https://github.com/the-hcma/domesti-bot/issues/249)) ([e5896e3](https://github.com/the-hcma/domesti-bot/commit/e5896e3d0d6e3eecda714773d453f77e65667131))
* Rules hub polish — wider layout, Conditions tab, menu fix ([#180](https://github.com/the-hcma/domesti-bot/issues/180)) ([f678932](https://github.com/the-hcma/domesti-bot/commit/f6789325c6af425e0b39737b3a213b226ef75149))
* rules UI types, mock fixtures, and data source ([#174](https://github.com/the-hcma/domesti-bot/issues/174)) ([4a70dad](https://github.com/the-hcma/domesti-bot/commit/4a70dadcb6f0c9a8201073ee3a398382d0c6f639))
* serve automation rules JSON to Automations UI ([#222](https://github.com/the-hcma/domesti-bot/issues/222)) ([339c784](https://github.com/the-hcma/domesti-bot/commit/339c784ac0ebd7d34d6b221471c48faeea298f57))
* server rule conditions and GET /v1/rules/status ([#229](https://github.com/the-hcma/domesti-bot/issues/229)) ([c64677c](https://github.com/the-hcma/domesti-bot/commit/c64677c3cebdfdd81e5e016f82476bfe6c285d62))
* show Vizio MAC address in Setup panel ([#272](https://github.com/the-hcma/domesti-bot/issues/272)) ([2e66ef7](https://github.com/the-hcma/domesti-bot/commit/2e66ef756aa1d1a1b7bd9b2561bab021ed90dc81))
* simplify Status tab and drill into Rules rule detail ([#230](https://github.com/the-hcma/domesti-bot/issues/230)) ([506c584](https://github.com/the-hcma/domesti-bot/commit/506c584c12f07888794e540de4c470a0a9acb622))
* tabbed Settings hub and domain-only My Tracks config ([#196](https://github.com/the-hcma/domesti-bot/issues/196)) ([7259079](https://github.com/the-hcma/domesti-bot/commit/7259079146f3a7919f4983f3de2b1f261133e31c))
* unified participant presence map with filters and zoom ([#185](https://github.com/the-hcma/domesti-bot/issues/185)) ([9761ca1](https://github.com/the-hcma/domesti-bot/commit/9761ca15419a045d097a365708216b1c9abfa125))
* wire Mail tab to live SMTP API ([#187](https://github.com/the-hcma/domesti-bot/issues/187)) ([6eade78](https://github.com/the-hcma/domesti-bot/commit/6eade78421ea1f9147cf19ee5f7b6b40d446c626))


### Bug Fixes

* align log columns and show locale timestamps in UI ([#214](https://github.com/the-hcma/domesti-bot/issues/214)) ([9e98a5d](https://github.com/the-hcma/domesti-bot/commit/9e98a5dd8b3dce2c2bbfe5494bb5fa25b8ae38e5))
* Automations dialog theme and default mail domain from UI URL ([#190](https://github.com/the-hcma/domesti-bot/issues/190)) ([f830441](https://github.com/the-hcma/domesti-bot/commit/f830441e5d2024f9ccbdd6d002478071c6e8dcbc))
* bound after-sunset and before-sunrise windows at midnight ([#194](https://github.com/the-hcma/domesti-bot/issues/194)) ([f5a70b7](https://github.com/the-hcma/domesti-bot/commit/f5a70b707725a4ab2ecb0cdb0c3174e0efcaef27))
* cap Vizio bootstrap WoL wait and improve discovery logging ([#295](https://github.com/the-hcma/domesti-bot/issues/295)) ([9a3c235](https://github.com/the-hcma/domesti-bot/commit/9a3c23524995e4997327744d257c38c5d472e850))
* **ci:** delete Graphite MQ staging branches when PR closes ([#233](https://github.com/the-hcma/domesti-bot/issues/233)) ([331c597](https://github.com/the-hcma/domesti-bot/commit/331c597dd6c78d03b827469b0a558ead6c8ccdc7))
* **ci:** key CI concurrency on head SHA ([#240](https://github.com/the-hcma/domesti-bot/issues/240)) ([a28eb49](https://github.com/the-hcma/domesti-bot/commit/a28eb492b9712268b04e09364e7acc3038131191))
* **ci:** run CI after Graphite restack without push fallback ([#252](https://github.com/the-hcma/domesti-bot/issues/252)) ([63c9757](https://github.com/the-hcma/domesti-bot/commit/63c9757c0ea8cc3bdb1208e31d303b307edae767))
* **ci:** run CI on Graphite restack (push fallback + guard dedup) ([#255](https://github.com/the-hcma/domesti-bot/issues/255)) ([64f4d34](https://github.com/the-hcma/domesti-bot/commit/64f4d34c501fb8b8ee89f47701b84a5b0aa9cb23))
* **ci:** skip duplicate push CI when an open PR exists ([#275](https://github.com/the-hcma/domesti-bot/issues/275)) ([744d054](https://github.com/the-hcma/domesti-bot/commit/744d0549322654834757504bd1fa519161e56e5c))
* **ci:** skip duplicate push CI when an open PR exists ([#300](https://github.com/the-hcma/domesti-bot/issues/300)) ([1b4b2d0](https://github.com/the-hcma/domesti-bot/commit/1b4b2d0dd008507da0b303a6cb6aba7d0fa03156))
* **ci:** sync canonical secret-scan script ([#223](https://github.com/the-hcma/domesti-bot/issues/223)) ([d1e4894](https://github.com/the-hcma/domesti-bot/commit/d1e4894bfce332e4576a7b73645ef5cd8f7c799b))
* **ci:** sync canonical secret-scan script ([#231](https://github.com/the-hcma/domesti-bot/issues/231)) ([e1a6a5a](https://github.com/the-hcma/domesti-bot/commit/e1a6a5abe0ab28ee9b1ca85534393207c51292d2))
* **ci:** use canonical secret-scan job ([#224](https://github.com/the-hcma/domesti-bot/issues/224)) ([f214545](https://github.com/the-hcma/domesti-bot/commit/f214545044d877c5797f33de8704dd53e03cf04a))
* complete automations UI polish gaps from review ([#207](https://github.com/the-hcma/domesti-bot/issues/207)) ([0d51e53](https://github.com/the-hcma/domesti-bot/commit/0d51e53aaadcbf14aced4a179a01e628d37e3c52))
* contain map tooltips and add Participants hover details ([#188](https://github.com/the-hcma/domesti-bot/issues/188)) ([268a643](https://github.com/the-hcma/domesti-bot/commit/268a643b771a650dcb3bfb1a2ddff27a1eca1161))
* demote static asset access logs including 404s to DEBUG ([#284](https://github.com/the-hcma/domesti-bot/issues/284)) ([ff8c06e](https://github.com/the-hcma/domesti-bot/commit/ff8c06e6862ad481105f0766fa8d4baf530112a3))
* **deps:** batch updates including CVE fixes ([#299](https://github.com/the-hcma/domesti-bot/issues/299)) ([c70d993](https://github.com/the-hcma/domesti-bot/commit/c70d9933d4c4cdc934d8023e402cc99fc6547fc9))
* edge-triggered automations status and roster display names ([#257](https://github.com/the-hcma/domesti-bot/issues/257)) ([cc4e9ad](https://github.com/the-hcma/domesti-bot/commit/cc4e9ad520c070fda32257709534e46c3f1c69af))
* gate geofence edge state on GPS accuracy ([#293](https://github.com/the-hcma/domesti-bot/issues/293)) ([28c6bc7](https://github.com/the-hcma/domesti-bot/commit/28c6bc75a402ac6b23f24fe2f35ecae0617cdb96))
* handle unreachable Vizio TVs in power state and turn-off ([#270](https://github.com/the-hcma/domesti-bot/issues/270)) ([0638e9d](https://github.com/the-hcma/domesti-bot/commit/0638e9d5f0d501618487d07170f87aec458dc6a4))
* harden My Tracks sync and tighten geofence tab layout ([#201](https://github.com/the-hcma/domesti-bot/issues/201)) ([2331ee7](https://github.com/the-hcma/domesti-bot/commit/2331ee7fa0bc435109e973558ef4e4471a080123))
* host participant map tooltips on shell to keep OSM tiles ([#219](https://github.com/the-hcma/domesti-bot/issues/219)) ([db0b87e](https://github.com/the-hcma/domesti-bot/commit/db0b87e42506517f8241082666bbe97e2ac2d294))
* improve Vizio settings UX and hot-reload after pairing ([#269](https://github.com/the-hcma/domesti-bot/issues/269)) ([67ccd8c](https://github.com/the-hcma/domesti-bot/commit/67ccd8c29354bda2d653a57912aed9031333b698))
* include accuracy_m in presence location store logs ([#289](https://github.com/the-hcma/domesti-bot/issues/289)) ([e62374a](https://github.com/the-hcma/domesti-bot/commit/e62374a4feec9c8fb25ba8372ab7cd3223f28aa2))
* instant Broken tooltip and address PR 261 review feedback ([#264](https://github.com/the-hcma/domesti-bot/issues/264)) ([ee7e280](https://github.com/the-hcma/domesti-bot/commit/ee7e280b3cd3e70f42d0a1250a7b044dcfbbe14f))
* keep cached Vizio TVs on rediscover and fast offline bootstrap ([#278](https://github.com/the-hcma/domesti-bot/issues/278)) ([a800a41](https://github.com/the-hcma/domesti-bot/commit/a800a41ecdfa1f2a754ca1cf8ddcd8d97dbf569c))
* keep UI responsive during offline Vizio polls ([#302](https://github.com/the-hcma/domesti-bot/issues/302)) ([e97f0f2](https://github.com/the-hcma/domesti-bot/commit/e97f0f2f7857f2983a5a4d06e9534568f74eae77))
* log and surface rule execution failures when notify fails ([#267](https://github.com/the-hcma/domesti-bot/issues/267)) ([d89d1a6](https://github.com/the-hcma/domesti-bot/commit/d89d1a6b774de22680cd7e58165f3c6254b20586))
* log transient device poll connect failures without tracebacks ([#286](https://github.com/the-hcma/domesti-bot/issues/286)) ([c534eae](https://github.com/the-hcma/domesti-bot/commit/c534eae842af21bf40de2b6d0530895c8ff2d838))
* Mail save/reset and instance link in test email ([#189](https://github.com/the-hcma/domesti-bot/issues/189)) ([8843f90](https://github.com/the-hcma/domesti-bot/commit/8843f90f1e46d8fa7c44345c71ee64bb691ed01e))
* polish My Tracks settings tab UX ([#212](https://github.com/the-hcma/domesti-bot/issues/212)) ([6305228](https://github.com/the-hcma/domesti-bot/commit/6305228332d8f41cab0610a94e476dee33d797da))
* polish my-tracks pairing UI and logging ([#210](https://github.com/the-hcma/domesti-bot/issues/210)) ([26c5d72](https://github.com/the-hcma/domesti-bot/commit/26c5d7222e0a38d80265b68221ca79e1a500e7dc))
* render participant presence mini maps on Status and Participants tabs ([#184](https://github.com/the-hcma/domesti-bot/issues/184)) ([aad7234](https://github.com/the-hcma/domesti-bot/commit/aad723424d883ae3f1d0b4af920c409cc1d10cff))
* replace Enabled toggle with Broken badge and accept relay SMTP ([#261](https://github.com/the-hcma/domesti-bot/issues/261)) ([2529d4b](https://github.com/the-hcma/domesti-bot/commit/2529d4b78dd6703944114936da3ebcd0f22cccfd))
* restore etc/systemd unit templates ([#305](https://github.com/the-hcma/domesti-bot/issues/305)) ([ddf9d51](https://github.com/the-hcma/domesti-bot/commit/ddf9d510d3127bdfb6e6db1db503a7d46f650af6))
* restore OSM tiles on Participants map and refresh My Tracks plan ([#217](https://github.com/the-hcma/domesti-bot/issues/217)) ([a83c446](https://github.com/the-hcma/domesti-bot/commit/a83c4465669a45b7270ae64a22746b2ec620dc99))
* show Henrique and geofence labels on presence map tooltips ([#226](https://github.com/the-hcma/domesti-bot/issues/226)) ([a24c026](https://github.com/the-hcma/domesti-bot/commit/a24c026df18c27be1826e708c31aca01b3964697))
* show TV tile icons for Vizio instead of bulb fallback ([#280](https://github.com/the-hcma/domesti-bot/issues/280)) ([31232dd](https://github.com/the-hcma/domesti-bot/commit/31232ddde674af743a1e124ce66fa8d7d8a56fa4))
* stop clipping participant map tooltips at map edges ([#218](https://github.com/the-hcma/domesti-bot/issues/218)) ([9ca4bf2](https://github.com/the-hcma/domesti-bot/commit/9ca4bf233b40e6744106326d547aea3e7d26ec18))
* stop relay key field stretching in My Tracks tab ([#213](https://github.com/the-hcma/domesti-bot/issues/213)) ([a1a72c3](https://github.com/the-hcma/domesti-bot/commit/a1a72c397fe39d51d3a372b1a37ae41521b7d87d))
* streamline My Tracks settings tab ([#211](https://github.com/the-hcma/domesti-bot/issues/211)) ([4b0f12a](https://github.com/the-hcma/domesti-bot/commit/4b0f12a8be49c2a8adfdf9744274239fc90fa68d))
* tag uvicorn startup/shutdown log lines as lifecycle ([#285](https://github.com/the-hcma/domesti-bot/issues/285)) ([ee1b6dd](https://github.com/the-hcma/domesti-bot/commit/ee1b6dd97334215044456b4089854393cb16fb5c))
* tighten logging format and demote HTTP access below INFO ([#215](https://github.com/the-hcma/domesti-bot/issues/215)) ([e12bf56](https://github.com/the-hcma/domesti-bot/commit/e12bf56876ce452cde8554cf061b47bbc6278561))
* treat Vizio cast playback as on and preserve state on API errors ([#292](https://github.com/the-hcma/domesti-bot/issues/292)) ([759ae59](https://github.com/the-hcma/domesti-bot/commit/759ae59677524e2038839a7c3662ba5c3af84878))
* use map hit-testing for participant hover tooltips ([#220](https://github.com/the-hcma/domesti-bot/issues/220)) ([c4af2cf](https://github.com/the-hcma/domesti-bot/commit/c4af2cf36269221f2ac1c49f2682ab0b19fcc03f))
* validate rule references and resolve roster user ids ([#258](https://github.com/the-hcma/domesti-bot/issues/258)) ([62ce539](https://github.com/the-hcma/domesti-bot/commit/62ce5395318bf71d302fe3efe2513c3542256647))
* widen participant map hover tooltips ([#191](https://github.com/the-hcma/domesti-bot/issues/191)) ([524c9eb](https://github.com/the-hcma/domesti-bot/commit/524c9eb1049c75768ed1518e6e2489b16b8e67ce))
* WoL bootstrap probe for Vizio and default unreachable polls to off ([#294](https://github.com/the-hcma/domesti-bot/issues/294)) ([bd41bbd](https://github.com/the-hcma/domesti-bot/commit/bd41bbd45d26cacc6a4ad2393946f3b90dd2e15d))


### Documentation

* add evening lights-off scheduled example rule ([#310](https://github.com/the-hcma/domesti-bot/issues/310)) ([7dcc68e](https://github.com/the-hcma/domesti-bot/commit/7dcc68eb8e1cb76a51fe90e30693f2ca4706e892))
* add my-tracks integration plan for domesti-bot ([#208](https://github.com/the-hcma/domesti-bot/issues/208)) ([0480b51](https://github.com/the-hcma/domesti-bot/commit/0480b518ffb1c9f4189168ca276dc54bd19a9018))
* clarify Dependabot version cooldown vs early security updates ([#169](https://github.com/the-hcma/domesti-bot/issues/169)) ([b30f25e](https://github.com/the-hcma/domesti-bot/commit/b30f25e248f141cc626e3126514ed2db44ead269))
* finish user/location nomenclature in planning docs ([#245](https://github.com/the-hcma/domesti-bot/issues/245)) ([235da07](https://github.com/the-hcma/domesti-bot/commit/235da07cc4da7c8ea646625220783d858ffb2f79))
* forbid agent writes on main worktree ([#171](https://github.com/the-hcma/domesti-bot/issues/171)) ([950ade5](https://github.com/the-hcma/domesti-bot/commit/950ade5809961910baafe73226f615d2d2a13928))
* plan scheduled rules, dwell, and device-state conditions ([#291](https://github.com/the-hcma/domesti-bot/issues/291)) ([499d82f](https://github.com/the-hcma/domesti-bot/commit/499d82f024ad2cdafa60dc61f6d744b9c48a4652))
* rule engine plan — UI-first mocks, my-tracks sunset, geofence map ([#172](https://github.com/the-hcma/domesti-bot/issues/172)) ([80ef480](https://github.com/the-hcma/domesti-bot/commit/80ef4807179b2a5ddfd4f8cd258238b616648627))
* rule engine plan for inspector, asyncio, and TS removal ([#225](https://github.com/the-hcma/domesti-bot/issues/225)) ([96faa0a](https://github.com/the-hcma/domesti-bot/commit/96faa0aa31f3c989107f885327647cb9459be36d))
* sync Phase 2a plan; remove while_true trigger ([#312](https://github.com/the-hcma/domesti-bot/issues/312)) ([86b1ff4](https://github.com/the-hcma/domesti-bot/commit/86b1ff4323a0cfc2aa84eb86e1c030834821caab))
* user/location nomenclature in planning docs ([#237](https://github.com/the-hcma/domesti-bot/issues/237)) ([8293cf4](https://github.com/the-hcma/domesti-bot/commit/8293cf449f563d1d68894893df4747fec83f2769))

## [1.0.1](https://github.com/the-hcma/domesti-bot/compare/v1.0.0...v1.0.1) (2026-05-27)


### Bug Fixes

* hard-fail on invalid domesti-bot.config.json ([#144](https://github.com/the-hcma/domesti-bot/issues/144)) ([52ecad5](https://github.com/the-hcma/domesti-bot/commit/52ecad5365b8c845b8fa68fa20fb5d16b6ddba8d))

## [1.0.0](https://github.com/the-hcma/domesti-bot/compare/v0.1.4...v1.0.0) (2026-05-27)


### ⚠ BREAKING CHANGES

* resume Sonos zones from stream favorites ([#143](https://github.com/the-hcma/domesti-bot/issues/143))

### Features

* resume Sonos zones from domesti-secrets stream favorites ([#141](https://github.com/the-hcma/domesti-bot/issues/141)) ([140dbcf](https://github.com/the-hcma/domesti-bot/commit/140dbcfdb963e0241e6695e72c2e06db54cc6ef6))
* resume Sonos zones from stream favorites ([#143](https://github.com/the-hcma/domesti-bot/issues/143)) ([67690f2](https://github.com/the-hcma/domesti-bot/commit/67690f2856f6ecf84aac0b6d2eacc585ded9bf28))

## [0.1.4](https://github.com/the-hcma/domesti-bot/compare/v0.1.3...v0.1.4) (2026-05-21)


### Bug Fixes

* **ci:** publish release-please checks correctly ([#128](https://github.com/the-hcma/domesti-bot/issues/128)) ([40f551d](https://github.com/the-hcma/domesti-bot/commit/40f551d3fbadf0235657b449c1dc4a0b323a55a2))
* **ci:** publish required checks on release-please PRs ([#127](https://github.com/the-hcma/domesti-bot/issues/127)) ([7ccb593](https://github.com/the-hcma/domesti-bot/commit/7ccb593148b04cd3a68d5183f6f369f6fc895207))
* **ci:** run release-PR checks on reopen ([#126](https://github.com/the-hcma/domesti-bot/issues/126)) ([8d1d869](https://github.com/the-hcma/domesti-bot/commit/8d1d869e08fef46fad90068393dab341006224cd))
* **ci:** run required checks on Release Please PRs ([#125](https://github.com/the-hcma/domesti-bot/issues/125)) ([28fe3e6](https://github.com/the-hcma/domesti-bot/commit/28fe3e64d0255ce7df9be56eb99d611cba5803f3))
* **on-deploy:** check web/node_modules before skipping deploy ([#124](https://github.com/the-hcma/domesti-bot/issues/124)) ([7d1d06b](https://github.com/the-hcma/domesti-bot/commit/7d1d06b01c0f8796e376239e3e0641b684586c79))
* **on-deploy:** stop false rebuilds from deploy-input mtimes ([#122](https://github.com/the-hcma/domesti-bot/issues/122)) ([0ea6382](https://github.com/the-hcma/domesti-bot/commit/0ea6382cdefa990029c132e35e6d6402d7ec4211))

## [0.1.3](https://github.com/the-hcma/domesti-bot/compare/v0.1.2...v0.1.3) (2026-05-21)


### Documentation

* require squash merge for Release Please changelog ([#120](https://github.com/the-hcma/domesti-bot/issues/120)) ([d74a3fd](https://github.com/the-hcma/domesti-bot/commit/d74a3fd64dd8eb02c5c6de4469f831ac169d0d9e))

## [0.1.2](https://github.com/the-hcma/domesti-bot/compare/v0.1.1...v0.1.2) (2026-05-21)


### Documentation

* document CVE exceptions for 10-day release age policy ([#113](https://github.com/the-hcma/domesti-bot/pull/113))
* shrink README mobile UI screenshot ([#108](https://github.com/the-hcma/domesti-bot/pull/108))
* simplify release-age policy to cutover-only grandfather ([#115](https://github.com/the-hcma/domesti-bot/pull/115))

## [0.1.1](https://github.com/the-hcma/domesti-bot/compare/v0.1.0...v0.1.1) (2026-05-19)

Documentation and dependency maintenance since the first PyPI release.

### Documentation

* PyPI badge, published-release notes, and updated publish checklists ([#103](https://github.com/the-hcma/domesti-bot/pull/103))
* Mobile UI screenshot in README (`docs/images/domesti-bot-mobile-ui.jpeg`) ([#105](https://github.com/the-hcma/domesti-bot/pull/105))

### Chore

* Dependency updates ([#104](https://github.com/the-hcma/domesti-bot/pull/104))

## 0.1.0 (2026-05-19)

First public release. Install with `pipx install domesti-bot` (see [RELEASING.md](docs/RELEASING.md)).

### Features

#### Core API & server

* Deferred device discovery, `/health`, and background state polling ([#15](https://github.com/the-hcma/domesti-bot/pull/15))
* `GET /v1/ui/state` and REST control for Kasa, Tailwind, and Sonos ([#5](https://github.com/the-hcma/domesti-bot/pull/5), [#6](https://github.com/the-hcma/domesti-bot/pull/6), [#7](https://github.com/the-hcma/domesti-bot/pull/7), [#29](https://github.com/the-hcma/domesti-bot/pull/29))
* `GET /v1/meta`, build metadata, and web brand mark ([#42](https://github.com/the-hcma/domesti-bot/pull/42))
* Per-device `exclude_from_global` preferences in SQLite ([#4](https://github.com/the-hcma/domesti-bot/pull/4))
* SQLAlchemy persistence and encrypted Tailwind token settings ([#56](https://github.com/the-hcma/domesti-bot/pull/56))
* `setup-secrets` REPL command ([#57](https://github.com/the-hcma/domesti-bot/pull/57))
* GoTailwind settings UI polish and hot-reload after token save ([#58](https://github.com/the-hcma/domesti-bot/pull/58))
* Kasa KLAP auth hints and `kasa-creds` REPL command ([#19](https://github.com/the-hcma/domesti-bot/pull/19), [#20](https://github.com/the-hcma/domesti-bot/pull/20))
* `--listen-all` for LAN test binds ([#34](https://github.com/the-hcma/domesti-bot/pull/34))
* Auto-open browser when running interactively on loopback ([#16](https://github.com/the-hcma/domesti-bot/pull/16))
* Google Cast temporarily disabled pending on/off fix ([#26](https://github.com/the-hcma/domesti-bot/pull/26))
* `on-deploy` rebuild when web bundle, venv, or inputs drift ([#70](https://github.com/the-hcma/domesti-bot/pull/70))
* PyPI packaging, console scripts, Release Please, and pipx docs ([#97](https://github.com/the-hcma/domesti-bot/pull/97))

#### Web UI

* TypeScript tile dashboard (pnpm + esbuild) ([#3](https://github.com/the-hcma/domesti-bot/pull/3))
* Unified tile toggles, optimistic updates, and connectivity framing ([#11](https://github.com/the-hcma/domesti-bot/pull/11), [#12](https://github.com/the-hcma/domesti-bot/pull/12), [#14](https://github.com/the-hcma/domesti-bot/pull/14), [#17](https://github.com/the-hcma/domesti-bot/pull/17), [#21](https://github.com/the-hcma/domesti-bot/pull/21), [#22](https://github.com/the-hcma/domesti-bot/pull/22))
* Bulk-off (per-family and global), exclude checkboxes, orange bulk buttons, and action toasts ([#24](https://github.com/the-hcma/domesti-bot/pull/24), [#25](https://github.com/the-hcma/domesti-bot/pull/25), [#27](https://github.com/the-hcma/domesti-bot/pull/27), [#77](https://github.com/the-hcma/domesti-bot/pull/77), [#96](https://github.com/the-hcma/domesti-bot/pull/96))
* Discovery spinner instead of a 503 error banner ([#28](https://github.com/the-hcma/domesti-bot/pull/28))
* Sonos zones in the tile UI and 409 action-error toasts ([#29](https://github.com/the-hcma/domesti-bot/pull/29), [#31](https://github.com/the-hcma/domesti-bot/pull/31))
* Per-family header icons ([#32](https://github.com/the-hcma/domesti-bot/pull/32))
* PWA manifest, service worker, install hint, and theme toggle ([#47](https://github.com/the-hcma/domesti-bot/pull/47), [#51](https://github.com/the-hcma/domesti-bot/pull/51), [#52](https://github.com/the-hcma/domesti-bot/pull/52), [#53](https://github.com/the-hcma/domesti-bot/pull/53))
* Compact mobile tile layout, static SVG icons, and typography polish ([#61](https://github.com/the-hcma/domesti-bot/pull/61)–[#67](https://github.com/the-hcma/domesti-bot/pull/67), [#71](https://github.com/the-hcma/domesti-bot/pull/71)–[#73](https://github.com/the-hcma/domesti-bot/pull/73), [#76](https://github.com/the-hcma/domesti-bot/pull/76), [#81](https://github.com/the-hcma/domesti-bot/pull/81)–[#87](https://github.com/the-hcma/domesti-bot/pull/87))
* About dialog, empty-discovery mascot, and brand tooltip ([#50](https://github.com/the-hcma/domesti-bot/pull/50), [#64](https://github.com/the-hcma/domesti-bot/pull/64), [#72](https://github.com/the-hcma/domesti-bot/pull/72), [#76](https://github.com/the-hcma/domesti-bot/pull/76))

### Bug Fixes

* Kasa discovery dedup by host ([#18](https://github.com/the-hcma/domesti-bot/pull/18))
* Tailwind open/close idempotent for global all-off ([#23](https://github.com/the-hcma/domesti-bot/pull/23))
* Chromecast session teardown on turn-off ([#2](https://github.com/the-hcma/domesti-bot/pull/2))
* Compact/mobile layout, labels, icons, and scroll preservation ([#62](https://github.com/the-hcma/domesti-bot/pull/62), [#63](https://github.com/the-hcma/domesti-bot/pull/63), [#68](https://github.com/the-hcma/domesti-bot/pull/68), [#74](https://github.com/the-hcma/domesti-bot/pull/74), [#84](https://github.com/the-hcma/domesti-bot/pull/84), [#88](https://github.com/the-hcma/domesti-bot/pull/88), [#89](https://github.com/the-hcma/domesti-bot/pull/89))
* PWA cache bump and blank-page boot hint ([#69](https://github.com/the-hcma/domesti-bot/pull/69), [#49](https://github.com/the-hcma/domesti-bot/pull/49))
* Tailwind token dialog UX ([#59](https://github.com/the-hcma/domesti-bot/pull/59), [#60](https://github.com/the-hcma/domesti-bot/pull/60))
* Refresh device labels from hardware on cache reconnect ([#91](https://github.com/the-hcma/domesti-bot/pull/91))
* About dialog fonts on tablet ([#101](https://github.com/the-hcma/domesti-bot/pull/101))
* Global bulk-off when tiles still looked active ([#102](https://github.com/the-hcma/domesti-bot/pull/102))

### Chore & documentation

* PR-only workflow and pre-push hook ([#1](https://github.com/the-hcma/domesti-bot/pull/1))
* Rename user-facing branding to domesti-bot ([#8](https://github.com/the-hcma/domesti-bot/pull/8))
* `http.HTTPStatus`, context managers, and code-style conventions ([#9](https://github.com/the-hcma/domesti-bot/pull/9))
* Parallel hermetic CI, browser job split, dev dependency group ([#40](https://github.com/the-hcma/domesti-bot/pull/40), [#75](https://github.com/the-hcma/domesti-bot/pull/75))
* Systemd user unit (LAN bind, health check) ([#41](https://github.com/the-hcma/domesti-bot/pull/41), [#46](https://github.com/the-hcma/domesti-bot/pull/46), [#48](https://github.com/the-hcma/domesti-bot/pull/48))
* CODEOWNERS, Dependabot, and Graphite merge queue docs ([#33](https://github.com/the-hcma/domesti-bot/pull/33), [#83](https://github.com/the-hcma/domesti-bot/pull/83))
* MIT license, README, and roadmap PLAN ([#39](https://github.com/the-hcma/domesti-bot/pull/39), [#54](https://github.com/the-hcma/domesti-bot/pull/54), [#78](https://github.com/the-hcma/domesti-bot/pull/78))
* Quieter `/v1/ui/state` access logs ([#30](https://github.com/the-hcma/domesti-bot/pull/30))
* Dependency updates ([#44](https://github.com/the-hcma/domesti-bot/pull/44), [#55](https://github.com/the-hcma/domesti-bot/pull/55), [#79](https://github.com/the-hcma/domesti-bot/pull/79), [#94](https://github.com/the-hcma/domesti-bot/pull/94), [#99](https://github.com/the-hcma/domesti-bot/pull/99))
* Repository-helpers `on-deploy-deps` integration ([#92](https://github.com/the-hcma/domesti-bot/pull/92), [#93](https://github.com/the-hcma/domesti-bot/pull/93))
