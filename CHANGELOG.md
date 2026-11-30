# Changelog

## [0.2.0](https://github.com/tpham1467/reviewloop/compare/v0.1.0...v0.2.0) (2026-11-30)


### Features

* **agents:** run Claude Code, Codex and Cursor through their SDKs ([#36](https://github.com/tpham1467/reviewloop/issues/36)) ([a0838e5](https://github.com/tpham1467/reviewloop/commit/a0838e5b954d185d074564c99339084a53311161))
* feed CI tool reports (SARIF) into the review as hints ([#32](https://github.com/tpham1467/reviewloop/issues/32)) ([ed45885](https://github.com/tpham1467/reviewloop/commit/ed45885d88adcfd528cbe33ceb364407ad0cff5b))


### Bug Fixes

* **agents:** allow the Claude output file by absolute path ([#37](https://github.com/tpham1467/reviewloop/issues/37)) ([25d9575](https://github.com/tpham1467/reviewloop/commit/25d9575633c0ae6a1737b6f67a0e559fc0e57ac9))
* **eval:** review the AACR PR diff, not the reverse range ([#33](https://github.com/tpham1467/reviewloop/issues/33)) ([d6f8374](https://github.com/tpham1467/reviewloop/commit/d6f83748b80af09d05c16503efa445e3a7cdbf00))


### Documentation

* add large-PR, tool-report and quality-gate points to the comparison ([#35](https://github.com/tpham1467/reviewloop/issues/35)) ([7b4a322](https://github.com/tpham1467/reviewloop/commit/7b4a322efb20c4ab4359270c7ef7e79a950c7144))
* publish AACR-Bench v2 results in the README ([#38](https://github.com/tpham1467/reviewloop/issues/38)) ([026cb83](https://github.com/tpham1467/reviewloop/commit/026cb837d5d69ef07ca8e29e498c43293127ef4c))
* replace the pre-release status now that 0.1.0 is published ([#39](https://github.com/tpham1467/reviewloop/issues/39)) ([3c6ce65](https://github.com/tpham1467/reviewloop/commit/3c6ce6550a3d58216a798aafc05702ca6893ed9a))
* report official AACR-Bench v1 results in the README ([#40](https://github.com/tpham1467/reviewloop/issues/40)) ([9f5f25b](https://github.com/tpham1467/reviewloop/commit/9f5f25b1c434316e00114cf08819d80b6ef5c6d1))
* shorten the README evaluation section ([#41](https://github.com/tpham1467/reviewloop/issues/41)) ([0b25e1c](https://github.com/tpham1467/reviewloop/commit/0b25e1cefa5f54c5c5b39240b76b4aec2b5a8a21))

## 0.1.0 (2026-11-28)


### Features

* **agents:** Codex and Cursor adapters ([#14](https://github.com/tpham1467/reviewloop/issues/14)) ([ef02ac7](https://github.com/tpham1467/reviewloop/commit/ef02ac72b6c3b355595ad383cc98e6faa6b7136f))
* **agents:** sandbox, repair loop, Claude Code adapter ([#13](https://github.com/tpham1467/reviewloop/issues/13)) ([37eff01](https://github.com/tpham1467/reviewloop/commit/37eff017e78f4fa0f3b8b50b6e9e26080dab9f4d))
* **anchor:** diff parsing and quote-based anchoring ([#10](https://github.com/tpham1467/reviewloop/issues/10)) ([f357cba](https://github.com/tpham1467/reviewloop/commit/f357cba781c7b49c63bfed296207fe65605e99ed))
* **bitbucket:** Bitbucket Cloud adapter ([#11](https://github.com/tpham1467/reviewloop/issues/11)) ([ea90bab](https://github.com/tpham1467/reviewloop/commit/ea90baba8911d93a3e42c46324a15e2ca5f76d59))
* **bitbucket:** Bitbucket DC adapter and Jenkins example ([#12](https://github.com/tpham1467/reviewloop/issues/12)) ([ebadba3](https://github.com/tpham1467/reviewloop/commit/ebadba3cd9eb2c5499c72a2bcca28e1db0946b5e))
* **cli:** commands and event dispatch ([#20](https://github.com/tpham1467/reviewloop/issues/20)) ([1271689](https://github.com/tpham1467/reviewloop/commit/1271689abb6305590f22a04f3701df5c3d256915))
* **core:** models and adapter protocols ([#1](https://github.com/tpham1467/reviewloop/issues/1)) ([983d028](https://github.com/tpham1467/reviewloop/commit/983d028fec136411261517c8e7c25829eb6661c2))
* **eval:** seeded cases, AACR subset and scorer ([#17](https://github.com/tpham1467/reviewloop/issues/17)) ([864e956](https://github.com/tpham1467/reviewloop/commit/864e9566a9a840928cdcf13e389fff96dcd59d05))
* GitHub Action, GitLab component, image and docs ([#21](https://github.com/tpham1467/reviewloop/issues/21)) ([f9bd6b6](https://github.com/tpham1467/reviewloop/commit/f9bd6b6889f6aea6f87617f3ebe0f6ae6197f31d))
* **github:** GitHub adapter ([#7](https://github.com/tpham1467/reviewloop/issues/7)) ([ec92e81](https://github.com/tpham1467/reviewloop/commit/ec92e81cd0bf46b0cfad91b547fe1352f1413b03))
* **gitlab:** GitLab adapter ([#8](https://github.com/tpham1467/reviewloop/issues/8)) ([3f333b6](https://github.com/tpham1467/reviewloop/commit/3f333b6adcd67fc03e634dc21b75478fee259888))
* **output:** JSON, SARIF, summary, exit codes ([#5](https://github.com/tpham1467/reviewloop/issues/5)) ([8d10edb](https://github.com/tpham1467/reviewloop/commit/8d10edb69fda7d115e7b0f62a97986b68485ecc6))
* **pipeline:** engine and initial review flow ([#15](https://github.com/tpham1467/reviewloop/issues/15)) ([02dccbb](https://github.com/tpham1467/reviewloop/commit/02dccbbf5c430d537e3070c1cb3e9a2cd926d095))
* **pipeline:** follow-up flow ([#19](https://github.com/tpham1467/reviewloop/issues/19)) ([0c72c6d](https://github.com/tpham1467/reviewloop/commit/0c72c6df3f30c1d6a45939480563c5b7170d582e))
* **pipeline:** large-diff split review ([#18](https://github.com/tpham1467/reviewloop/issues/18)) ([6466c07](https://github.com/tpham1467/reviewloop/commit/6466c0734f127151471f1e3bea91833c728b4163))
* **security:** opengrep and gitleaks runners ([#3](https://github.com/tpham1467/reviewloop/issues/3)) ([6410368](https://github.com/tpham1467/reviewloop/commit/64103686fd08ff46c9822dc0bdb34112db4b16e0))
* **skills:** review skills, stack rules and output schemas ([#9](https://github.com/tpham1467/reviewloop/issues/9)) ([c1dbfe5](https://github.com/tpham1467/reviewloop/commit/c1dbfe59121ab0970ef028f0a24b25420e0b5257))
* **state:** config schema and hidden markers ([#2](https://github.com/tpham1467/reviewloop/issues/2)) ([a2080ad](https://github.com/tpham1467/reviewloop/commit/a2080adf3fade581162c45e53d9e9886873b7af3))
* **trackers:** GitHub, GitLab and Jira tickets ([#4](https://github.com/tpham1467/reviewloop/issues/4)) ([e62fe13](https://github.com/tpham1467/reviewloop/commit/e62fe139a96a85cc84feed653602be8d07a1eedf))


### Bug Fixes

* final review findings for milestone 1 ([#23](https://github.com/tpham1467/reviewloop/issues/23)) ([e863a7a](https://github.com/tpham1467/reviewloop/commit/e863a7aff2e55756b9ec13629eb94b89bb4ace21))
* **github:** keep a re-check green when the token cannot resolve threads ([#30](https://github.com/tpham1467/reviewloop/issues/30)) ([f7f12b5](https://github.com/tpham1467/reviewloop/commit/f7f12b5a4766e8e6c3897bf84d2c72686aaba12e))


### Documentation

* add a demo animation of inline findings to the README ([#29](https://github.com/tpham1467/reviewloop/issues/29)) ([a1bf602](https://github.com/tpham1467/reviewloop/commit/a1bf60298182bffdc3d506758744e37f53c566ee))
* add the release guide to the site navigation ([#22](https://github.com/tpham1467/reviewloop/issues/22)) ([7a05ec4](https://github.com/tpham1467/reviewloop/commit/7a05ec4cd330f0d1d6287f39e3fbb60f6cb6d153))
* compare reviewloop with other AI review tools ([#28](https://github.com/tpham1467/reviewloop/issues/28)) ([bcbef0b](https://github.com/tpham1467/reviewloop/commit/bcbef0b5aaf1f8cc6e6b9b36efa326a3177b1db7))
* condense the README, add eval results and a how-it-works diagram ([#31](https://github.com/tpham1467/reviewloop/issues/31)) ([01f98e9](https://github.com/tpham1467/reviewloop/commit/01f98e94850c3f652b3cf6c968cc0ad0b3ffc135))
* milestone 1 design and implementation plan ([4728132](https://github.com/tpham1467/reviewloop/commit/472813261ae1ad63aa163df34920c39bbc32cfaa))
* professional README with Vietnamese translation ([#26](https://github.com/tpham1467/reviewloop/issues/26)) ([5333997](https://github.com/tpham1467/reviewloop/commit/5333997e2dff7e6147d63f7bb25f8d37a1ec5b61))

## Changelog

All notable changes are recorded here. Releases are generated from Conventional Commits.

## Unreleased

- Repository bootstrap.
