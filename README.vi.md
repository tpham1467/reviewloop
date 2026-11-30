<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img alt="reviewloop" src="docs/assets/logo.svg" width="300">
  </picture>
</p>

<p align="center">
  <b>Công cụ review code bằng AI tự host, chạy trong CI của bạn, với coding agent và khóa API của chính bạn.</b>
</p>

<p align="center">
  <a href="https://github.com/tpham1467/reviewloop/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/tpham1467/reviewloop/ci.yml?branch=main&label=CI"></a>
  <a href="LICENSE"><img alt="Giấy phép: AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-blue"></a>
  <a href="pyproject.toml"><img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-blue"></a>
  <a href="https://pypi.org/project/reviewloop-ai/"><img alt="PyPI" src="https://img.shields.io/pypi/v/reviewloop-ai?label=PyPI"></a>
  <a href="https://github.com/marketplace/actions/reviewloop-ai-code-review"><img alt="GitHub Marketplace" src="https://img.shields.io/badge/Marketplace-reviewloop-blue?logo=github"></a>
  <a href="https://scorecard.dev/viewer/?uri=github.com/tpham1467/reviewloop"><img alt="OpenSSF Scorecard" src="https://api.scorecard.dev/projects/github.com/tpham1467/reviewloop/badge"></a>
  <a href="https://tpham1467.github.io/reviewloop/"><img alt="Tài liệu" src="https://img.shields.io/badge/docs-mkdocs-blue"></a>
</p>

<p align="center">
  <a href="README.md">English</a> | <b>Tiếng Việt</b>
</p>

<p align="center">
  <a href="docs/index.md">Tài liệu</a> ·
  <a href="#bắt-đầu-nhanh">Bắt đầu nhanh</a> ·
  <a href="docs/configuration.md">Cấu hình</a> ·
  <a href="#cách-hoạt-động">Cách hoạt động</a> ·
  <a href="#đánh-giá">Đánh giá</a> ·
  <a href="#so-sánh-với-các-công-cụ-khác">So sánh</a> ·
  <a href="CONTRIBUTING.md">Đóng góp</a>
</p>

<p align="center">
  <img alt="reviewloop đăng một finding vào dòng 12 của một pull request thật, kèm gợi ý sửa commit được bằng một cú nhấp, rồi chỉ ra lỗi giá do client gửi lên" src="docs/assets/demo-findings.webp" width="860"><br>
  <sub>Một lần chạy thật trên pull request thử nghiệm: finding nằm đúng dòng, kèm gợi ý sửa commit được.</sub>
</p>

---

> Tài liệu chi tiết trong `docs/` hiện chỉ có bằng tiếng Anh.

## reviewloop là gì

reviewloop là một job trong CI của bạn. Nó chạy một coding agent (Claude Code) bằng key của chính bạn và đăng kết quả
review lên pull request. Không server, không tài khoản, không telemetry. Ví dụ thật:
[reviewloop-demo #3](https://github.com/tpham1467/reviewloop-demo/pull/3).

> **Trạng thái:** `0.x`, đã phát hành: [`reviewloop-ai`](https://pypi.org/project/reviewloop-ai/) trên PyPI, image
> `ghcr.io/tpham1467/reviewloop` và tag action `v0`. Component GitLab chưa lên CI/CD Catalog; tạm thời tham chiếu
> component bằng tag cụ thể.

## Tính năng

- **Finding inline đúng dòng**, định vị theo đoạn code được trích, kèm gợi ý sửa commit bằng một cú nhấp.
- **Kiểm tra lại theo lệnh:** `/reviewloop recheck` trả lời trong từng thread đang mở và resolve thread đã sửa.
- **Nhánh bảo mật:** gitleaks và opengrep, rồi một agent bảo mật và một lượt xác minh độc lập.
- **Quality gate** loại finding mà diff chứng minh là sai, không bao giờ loại finding critical hay thuộc nhóm được bảo vệ.
- **Không bỏ sót im lặng:** mỗi file kết thúc là đã review, bị loại trừ hoặc lỗi; có JSON + SARIF; exit code có thể
  làm job thất bại.
- **Giải thích kết quả tool của bạn:** trỏ reviewloop tới file SARIF mà build hay linter đã sinh ra; agent xác minh
  những cảnh báo nằm trên dòng thay đổi.
- **Agent trong sandbox:** git chỉ đọc, không có token VCS, một output JSON được reviewloop kiểm tra trước khi đăng.

## Cách hoạt động

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/how-it-works-dark.svg">
  <img alt="Một pull request hoặc comment /reviewloop review khởi động job trên CI runner của bạn. reviewloop dựng context từ nhánh đích, rồi chạy các agent review code, bảo mật và tổng quan PR trong sandbox. Quality gate lọc finding, mỗi finding được neo vào đoạn code trích dẫn, rồi reviewloop đăng comment inline, comment tổng kết và kết quả JSON, SARIF. Sau khi sửa, /reviewloop recheck trả lời trong từng thread và resolve thread đã sửa." src="docs/assets/how-it-works-light.svg" width="100%">
</picture>

Cấu hình và rule được đọc từ nhánh đích, nên pull request không thể đổi cách chính nó được review.
Từng bước: [How a review runs](docs/index.md#how-a-review-runs).

## Bắt đầu nhanh

**GitHub Actions.** Thêm secret `ANTHROPIC_API_KEY`, rồi lưu
[`examples/github-workflow.yml`](examples/github-workflow.yml) thành `.github/workflows/reviewloop.yml`:

<details>
<summary>Workflow</summary>

```yaml
name: reviewloop

on:
  pull_request:
    types: [opened, reopened, ready_for_review]
  issue_comment:
    types: [created]

permissions:
  contents: write
  pull-requests: write

jobs:
  review:
    if: >-
      github.event_name == 'pull_request' ||
      (github.event.issue.pull_request && startsWith(github.event.comment.body, '/reviewloop') &&
       contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association))
    concurrency:
      group: reviewloop-${{ github.event.pull_request.number || github.event.issue.number }}
      cancel-in-progress: true
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          ref: ${{ github.event.pull_request.base.ref || github.event.repository.default_branch }}
          fetch-depth: 0
          persist-credentials: false
      - name: Fetch the pull request head
        env:
          PR_NUMBER: ${{ github.event.pull_request.number || github.event.issue.number }}
          GH_TOKEN: ${{ github.token }}
        run: |
          auth=$(printf 'x-access-token:%s' "$GH_TOKEN" | base64 -w0)
          echo "::add-mask::$auth"
          git -c "http.https://github.com/.extraheader=Authorization: Basic $auth" \
            fetch --no-tags origin "+refs/pull/${PR_NUMBER}/head:refs/remotes/pull/${PR_NUMBER}/head"
      - uses: tpham1467/reviewloop@v0
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

</details>

Mở một pull request. Sau khi push bản sửa, comment `/reviewloop recheck`.

## Nền tảng

| Git provider | CI | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| GitHub | GitHub Actions | Hỗ trợ | Lệnh từ comment, gợi ý sửa một cú nhấp |
| GitLab (.com và self-managed) | GitLab CI | Hỗ trợ | Lệnh qua Comments webhook |
| Bitbucket Cloud | Bitbucket Pipelines | Xem trước | Không có gợi ý sửa một cú nhấp; lệnh qua custom pipeline |
| Bitbucket Data Center | Jenkins | Xem trước | Không có gợi ý sửa một cú nhấp; cần Bitbucket DC 8.0+ để resolve thread |
| Azure DevOps Repos | Azure Pipelines | Chưa hỗ trợ | |
| Gitea / Forgejo | Gitea Actions / Forgejo Actions | Chưa hỗ trợ | |
| Gerrit | Zuul, Jenkins | Chưa hỗ trợ | |

Cài đặt: [GitHub](docs/getting-started/github.md) · [GitLab](docs/getting-started/gitlab.md) ·
[Bitbucket Cloud](docs/getting-started/bitbucket-cloud.md) ·
[Bitbucket Data Center + Jenkins](docs/getting-started/bitbucket-dc-jenkins.md).
Cần provider khác? [Mở issue](https://github.com/tpham1467/reviewloop/issues/new).

## Đánh giá

21 pull request được cài sẵn lỗi, trải trên C#, Go, Java, PHP / Laravel, Python / Django, TypeScript / NestJS và
React, mỗi pull request có một lỗi đã biết. Bộ chấm điểm tất định so khớp finding theo file, cửa sổ 3 dòng và nhóm
lỗi, không dùng LLM làm giám khảo. Chạy ngày 2026-11-28 trên `main` với Claude Code, hai model chạy cùng lúc trên một máy;
[phương pháp và các case](eval/).

| Model | Precision | Recall | TP / FP / FN | Thời gian |
| --- | --- | --- | --- | --- |
| Claude Opus 5.5 | 0.68 | 0.90 | 19 / 9 / 2 | 25,3 phút |
| Claude Sonnet 5.5 | 0.62 | 0.86 | 18 / 11 / 3 | 10,7 phút |

Ngưỡng tối thiểu để phát hành: recall 0.6, precision 0.5. FP ở đây là mọi finding ngoài lỗi được cài, nên một số là
vấn đề thật nhưng không nằm trong kịch bản.

### AACR-Bench

[AACR-Bench](https://github.com/alibaba/aacr-bench) v1: 196 pull request thật trên GitHub từ 50 repository, kèm 1.506
bình luận review đã được người kiểm tra. Chấm bằng chính evaluator của bộ benchmark (`evaluation/` tại 5d8478e, so
khớp ngữ nghĩa theo file, chế độ mặc định), giám khảo là Claude Opus 5.5. Review qua Claude Code với effort medium,
nhiều PR song song, trên `main` (25d9575), ngày 2026-11-29 và 2026-11-30. Mọi PR đều được review, không thiếu PR nào.

| Công cụ | Model | Precision | Recall | F1 | Số finding | Thời gian TB / PR |
| --- | --- | --- | --- | --- | --- | --- |
| reviewloop | Claude Sonnet 5.5 | 45.7 | 13.4 | 20.7 | 396 | 200 s |
| reviewloop | Claude Opus 4.6 | 44.2 | 11.8 | 18.6 | 353 | 641 s |

Để tham khảo, [bảng xếp hạng Open Code Review](https://github.com/alibaba/open-code-review) trên cùng bộ v1: mục cao
nhất, OCR với Claude-4.6-Opus, đạt F1 25.1 (precision 33.9, recall 20.0); Claude Code dùng riêng với Claude-4.6-Opus
đạt 11.57 (precision 7.23, recall 28.9); precision cao nhất trên bảng là 37.8. Bảng không nêu giám khảo, nên các số
gần nhau nhưng không so sánh tuyệt đối được. reviewloop đăng ít finding: precision cao hơn mọi mục trên bảng, recall
thấp hơn các mục dẫn đầu.

GitHub không còn phục vụ commit của một số PR; các PR đó được dựng lại từ snapshot Hugging Face của bộ benchmark, giữ
nguyên diff base...head.

## So sánh với các công cụ khác

**Vì sao chọn reviewloop:**

- Chạy hoàn toàn trong CI của bạn, với agent và key của bạn; không nhà cung cấp nào giữ token repo của bạn.
- Mỗi finding nằm đúng các dòng mà nó trích dẫn, kèm gợi ý sửa một cú nhấp trên GitHub và GitLab.
- `/reviewloop recheck` trả lời trong từng thread và resolve các thread đã sửa.
- Review bảo mật: gitleaks trên các commit của PR, opengrep với rule của bạn, và hai agent bảo mật, agent thứ hai
  kiểm chứng finding của agent thứ nhất.
- PR lớn được chia thành nhóm và review song song; file không vừa được báo là thất bại, không bao giờ bị bỏ qua
  lặng lẽ.
- Đọc file SARIF mà build và linter của bạn đã sinh ra, rồi xác nhận các kết quả nằm trên dòng thay đổi.
- Quality gate loại finding mà diff chứng minh là sai, nhưng không bao giờ loại finding critical hoặc thuộc nhóm
  được bảo vệ.
- Tín hiệu cho CI: độ phủ từng file, exit code và SARIF.

| | reviewloop (AGPL-3.0) | OpenPR (MIT) | PR-Agent (MIT) | CodeRabbit | GitHub Copilot code review |
| --- | --- | --- | --- | --- | --- |
| Chạy ở đâu | CI của bạn | Agent CLI của bạn, trên máy bạn | CI, CLI hoặc server của bạn | SaaS; tự host với gói Enterprise | GitHub |
| Nhà cung cấp giữ token repo | Không | Không | Không | Có (SaaS) | — |
| Dùng model hoặc key của bạn | Có (Claude Code) | Có (agent CLI của bạn) | Có, qua LiteLLM | Chỉ khi tự host | Không |
| Nền tảng | GitHub, GitLab; Bitbucket bản xem trước | GitHub, GitLab, Bitbucket Cloud | GitHub, GitLab, Bitbucket, Azure DevOps, Gitea, Gerrit | GitHub, GitLab, Bitbucket, Azure DevOps | GitHub, Azure DevOps |
| Kiểm tra lại và resolve thread đã sửa | Có, theo lệnh | Khi review lại, nếu đã bật | Theo dõi finding đã xử lý | Sau khi push | Chưa rõ |
| Exit code và SARIF | Có | Chưa rõ | Label; SARIF chưa rõ | Status check; SARIF chưa rõ | Chưa rõ |
| PR lớn | Chia nhóm, không bỏ qua lặng lẽ | Cảnh báo khi quá 30 file | Patch lớn nhất trước, phần còn lại bỏ qua | 150 hoặc 300 file mỗi lần review | Không ghi giới hạn |
| Đọc kết quả analyzer từ CI của bạn (SARIF) | Có | Không | Chưa rõ | Tự chạy linter của nó | Chưa rõ |

Nguồn (cập nhật đến 2026-11), thêm công cụ khác, những gì reviewloop chưa làm được và khi nào nên chọn công cụ khác:
[Comparison](docs/comparison.md) (tiếng Anh). "Chưa rõ" nghĩa là tài liệu của nhà cung cấp không nói đến.

## Tài liệu

[How a review runs](docs/index.md#how-a-review-runs) ·
[Cấu hình](docs/configuration.md) ·
[Mô hình bảo mật](docs/security.md) ·
[Agent](docs/agents/claude-code.md) ·
[FAQ](docs/faq.md) ·
[So sánh](docs/comparison.md) ·
[Lộ trình](docs/index.md#roadmap) ·
[Đóng góp](CONTRIBUTING.md) ·
[Chính sách bảo mật](SECURITY.md)

## Giấy phép

reviewloop được cấp phép theo [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

reviewloop là dự án độc lập, không liên kết với và không được Anthropic bảo trợ. Claude Code được dùng theo điều khoản
của Anthropic; mỗi người dùng tự cung cấp thông tin xác thực của mình. Các tên sản phẩm khác thuộc về chủ sở hữu tương ứng.

## Lịch sử star

<a href="https://star-history.com/#tpham1467/reviewloop&Date">
  <img alt="Biểu đồ lịch sử star" src="https://api.star-history.com/svg?repos=tpham1467/reviewloop&type=Date" width="600">
</a>
