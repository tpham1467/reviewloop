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
  <a href="docs/security.md">Bảo mật</a> ·
  <a href="#so-sánh-với-các-công-cụ-khác">So sánh</a> ·
  <a href="CONTRIBUTING.md">Đóng góp</a>
</p>

<p align="center">
  <img alt="reviewloop đăng một finding vào dòng 6-7 của một pull request thật, kèm gợi ý sửa commit được bằng một cú nhấp" src="docs/assets/demo-findings.webp" width="860"><br>
  <sub>Một lần chạy thật trên pull request thử nghiệm: finding nằm đúng dòng, kèm gợi ý sửa commit được.</sub>
</p>

---

> Tài liệu chi tiết trong `docs/` hiện chỉ có bằng tiếng Anh.

## reviewloop là gì

reviewloop review pull request và merge request từ một job trong CI của bạn. Nó chạy một coding-agent CLI (mặc định
là Claude Code) bằng thông tin xác thực model của chính bạn, rồi đăng comment inline đúng vào dòng code liên quan, một
comment tổng kết kèm độ bao phủ theo từng file, và gợi ý sửa code áp dụng được bằng một cú nhấp trên nền tảng hỗ trợ.
Sau khi bạn push bản sửa, `/reviewloop recheck` xét từng thread xem lỗi đã được sửa chưa và resolve những thread đã sửa.

**Vì sao có reviewloop.** Phần lớn bot review là dịch vụ hosted: code của bạn đi tới nhà cung cấp, và nhà cung cấp giữ
token truy cập repository của bạn. reviewloop không có server, không cần tài khoản, không thu telemetry. Nó chạy ngay
nơi code của bạn đang nằm, và lời gọi ra ngoài duy nhất là lời gọi của agent CLI tới nhà cung cấp model bạn đã chọn.

> **Trạng thái:** chưa phát hành. Chưa có phiên bản nào được phát hành: gói PyPI, container image, tag action `v0` và
> component trên GitLab CI/CD Catalog sẽ có từ bản phát hành đầu tiên (`0.1.0`).

## Tính năng

- **Review rồi recheck.** Review chạy khi pull request được mở hoặc khi có lệnh `/reviewloop review`. Sau đó
  `/reviewloop recheck` đánh giá từng thread còn mở là `fixed`, `not_fixed`, `valid_rebuttal` hoặc `no_response`, trả
  lời trong thread, và resolve những thread đã sửa hoặc phản biện hợp lệ. Chỉ push code thì không kích hoạt gì.
- **Comment neo theo đoạn code trích dẫn.** Mỗi finding trích nguyên văn đoạn code nó nói tới. reviewloop đặt comment
  theo đoạn trích đó trước, chỉ dùng số dòng do model đưa ra khi không còn cách nào khác, nên số dòng sai không làm
  comment lệch chỗ.
- **Gợi ý sửa một cú nhấp.** Trên GitHub và GitLab, finding có thể kèm khối suggestion gốc của nền tảng, chỉ khi nó
  thay đúng các dòng mà finding trích dẫn (phía code mới, tối đa 30 dòng, không áp dụng cho finding bảo mật).
- **Quality gate không bỏ sót điều quan trọng.** Một lượt agent loại các finding mà diff chứng minh là sai và viết lại
  các finding mơ hồ. Finding thuộc nhóm được bảo vệ (hợp đồng API, đồng thời, phân quyền, mất dữ liệu, an toàn null)
  và mọi finding critical không bao giờ bị loại. Finding trùng với lần review trước bị loại theo fingerprint.
- **Quét secret và nhánh bảo mật.** gitleaks quét các commit của pull request; secret đã nằm trong lịch sử vẫn là
  finding critical kể cả khi commit sau đã xóa nó. opengrep chỉ chạy khi bạn cung cấp rule. Hai agent bảo mật (review,
  rồi kiểm chứng độc lập) chạy song song với review chính.
- **Chia nhỏ diff lớn.** Khi số dòng thay đổi vượt `large_diff_lines` (mặc định 3000), diff được chia theo thư mục
  thành tối đa 20 nhóm, review bởi tối đa 5 lượt agent cùng lúc.
- **Không bỏ qua file nào mà không báo.** Mỗi file thay đổi kết thúc ở trạng thái `reviewed`, `excluded` (kèm lý do)
  hoặc `failed`. Mã thoát: `0` thành công, `1` có finding từ mức `fail_on` trở lên, `2` lỗi hạ tầng hoặc có file lỗi.
- **Agent chạy trong sandbox, không có token VCS.** Agent đọc một bản sao checkout không chứa thông tin xác thực, chỉ
  được chạy `git log|blame|show|diff`, và ghi đúng một file JSON. reviewloop kiểm tra file đó rồi mới đăng. Mọi thay
  đổi khác làm lượt chạy thất bại.
- **Đầu ra được che secret.** Mọi comment, dòng log và artifact đều qua bước che secret, và văn bản được đăng không thể
  giả marker của reviewloop hay kích hoạt lệnh mới.
- **Không server, không database.** Trạng thái lưu trong các marker HTML ẩn ở chính comment của bot, và được phân tích
  như dữ liệu không tin cậy.
- **Kết quả máy đọc được.** `reviewloop.json` (finding và độ bao phủ từng file) và `reviewloop.sarif` (SARIF 2.1.0)
  được ghi vào thư mục làm việc của job.
- **Hiểu ngữ cảnh.** Rule có sẵn cho C#, Django, Go, Java, Laravel, NestJS, PHP, Python, React và TypeScript được chọn
  theo các file thay đổi; rule riêng của repository và ticket liên kết (GitHub Issues, GitLab Issues, Jira) được thêm vào.

## Cách hoạt động

```mermaid
flowchart TD
    open["Pull request được mở"] --> job
    cmd["Comment: /reviewloop review"] --> job
    job["Job CI trên runner của bạn, với thông tin xác thực của bạn"] --> diff

    subgraph rl["reviewloop"]
        diff["Diff + ngữ cảnh: cấu hình và rule từ nhánh đích, ticket"]
        diff --> agent["Agent review trong sandbox"]
        diff --> scan["gitleaks / opengrep + agent bảo mật"]
        agent --> gate["Quality gate"]
        scan --> gate
        gate --> anchor["Neo từng finding theo đoạn code trích dẫn"]
    end

    anchor --> post["Comment inline + tổng kết, artifact JSON và SARIF"]
    post --> recheck["Comment: /reviewloop recheck"]
    recheck --> verdict["Kết luận từng thread: fixed, not_fixed, valid_rebuttal, no_response"]
    verdict --> resolve["Trả lời từng thread, resolve thread đã sửa"]
```

Cấu hình và file rule luôn được đọc từ nhánh đích, nên pull request không thể thay đổi cách chính nó được review. Các
bước chi tiết của pipeline có trong [tài liệu](docs/index.md#how-a-review-runs).

## Bắt đầu nhanh

### GitHub Actions

1. Thêm secret `ANTHROPIC_API_KEY` cho repository (các loại thông tin xác thực khác:
   [Claude Code](docs/agents/claude-code.md)).
2. Lưu nội dung sau thành `.github/workflows/reviewloop.yml`. Đây là
   [`examples/github-workflow.yml`](examples/github-workflow.yml) đã bỏ phần chú thích:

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
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: reviewloop
          path: |
            reviewloop.json
            reviewloop.sarif
          if-no-files-found: ignore
```

3. Mở một pull request. Sau khi push bản sửa, comment `/reviewloop recheck`.

Bộ lọc `author_association` chỉ để tiết kiệm phút chạy runner; chính reviewloop mới kiểm tra người comment có quyền
ghi. Vì sao `concurrency` đặt ở cấp job, và vì sao head chỉ được fetch mà không checkout:
[hướng dẫn GitHub](docs/getting-started/github.md#what-the-workflow-does).

### GitLab CI

1. Tạo project access token: role **Developer**, scope `api`.
2. Thêm các biến CI/CD có bật Masked, loại **Variable** (không phải File), không bật Protected:
   `REVIEWLOOP_GITLAB_TOKEN` và `ANTHROPIC_API_KEY`.
3. Thêm vào `.gitlab-ci.yml` (lấy từ [`examples/gitlab-ci.yml`](examples/gitlab-ci.yml)):

```yaml
include:
  - component: $CI_SERVER_FQDN/tpham1467/reviewloop/reviewloop@0
    inputs:
      agent: claude-code

workflow:
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_PIPELINE_SOURCE == "trigger"
    - if: $CI_COMMIT_BRANCH && $CI_OPEN_MERGE_REQUESTS
      when: never
    - if: $CI_COMMIT_BRANCH
```

4. Mở một merge request. Để dùng lệnh `/reviewloop`, thêm một Comments webhook gọi API trigger pipeline. Khi đó mỗi
   comment đều tạo một pipeline `trigger`, nên trước hết hãy loại các job khác của bạn khỏi pipeline này. Cả hai bước:
   [hướng dẫn GitLab](docs/getting-started/gitlab.md#5-commands-through-a-comments-webhook).

### Bitbucket và Jenkins

- **Bitbucket Cloud (Pipelines):** [hướng dẫn cài đặt](docs/getting-started/bitbucket-cloud.md) và
  [`examples/bitbucket-pipelines.yml`](examples/bitbucket-pipelines.yml).
- **Bitbucket Data Center với Jenkins:** [hướng dẫn cài đặt](docs/getting-started/bitbucket-dc-jenkins.md) và
  [`examples/Jenkinsfile`](examples/Jenkinsfile).

## Nền tảng

| Khả năng | GitHub Actions | GitLab CI | Bitbucket Pipelines | Jenkins + Bitbucket DC |
| --- | --- | --- | --- | --- |
| Trạng thái | Hỗ trợ | Hỗ trợ | Xem trước | Xem trước |
| Dạng tích hợp | Action `tpham1467/reviewloop@v0` | CI/CD component | Image trong `bitbucket-pipelines.yml` | Image trong `Jenkinsfile` |
| Review khi pull request được mở | Có | Có | Có | Có |
| Lệnh từ comment | Có | Có, qua Comments webhook | Không, chạy custom pipeline | Có, qua webhook |
| Comment inline | Có | Có | Có | Có |
| Gợi ý sửa một cú nhấp | Có | Có | Không | Không |
| Resolve thread đã sửa | Có | Có | Có | Có (Bitbucket DC 8.0+) |

Component GitLab chạy được trên GitLab.com và GitLab self-managed. Trên mọi nền tảng, pull request từ fork không được
review khi mở; người có quyền ghi bắt đầu review bằng lệnh `review`.

## So sánh với các công cụ khác

Tóm tắt ngắn, cập nhật đến 2026-11. Mỗi ô về sản phẩm khác đều có nguồn, kèm ghi chú và lưu ý cho từng công cụ, trong
[Nguồn và chi tiết](docs/comparison.md) (tiếng Anh). "Chưa rõ" nghĩa là tài liệu công khai của nhà cung cấp chưa trả lời
câu hỏi đó; "Không được liệt kê" nghĩa là nền tảng không có trong danh sách hỗ trợ của nhà cung cấp. Nếu thông tin
nào đã lỗi thời, hãy [mở issue](https://github.com/tpham1467/reviewloop/issues/new).

| | reviewloop | CodeRabbit | GitHub Copilot code review | Qodo (trước là Qodo Merge) | PR-Agent | Greptile | Sourcery | Claude Code GitHub Actions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Mã nguồn mở | Có, AGPL-3.0 | Không | Không | Không | Có, MIT | Không | Không | Phần action: MIT |
| Chạy ở đâu | CI của bạn | SaaS; tự host với gói Enterprise | GitHub | SaaS; on-premises với gói Enterprise | CI, CLI hoặc server của bạn | SaaS; tự host với gói Enterprise | SaaS; tự host với gói Enterprise | Runner GitHub Actions của bạn |
| Nhà cung cấp giữ token repo | Không | Có (SaaS) | — | Có (SaaS) | Không | Có (SaaS) | Có | Tùy chọn (Claude GitHub App) |
| Dùng model hoặc key của bạn | Có | Chỉ khi tự host | Không | Chỉ gói Enterprise | Có, qua LiteLLM | Chỉ khi tự host | Chỉ gói Enterprise | Có (Claude) |
| GitLab | Có | Có | Không được liệt kê | Có | Có | Có | Có | Beta |
| Bitbucket Cloud / Data Center | Xem trước / Xem trước | Có / Có | Không được liệt kê | Có / Có | Có / Có | Có / Enterprise | Không được liệt kê | — |
| Gợi ý sửa một cú nhấp | GitHub, GitLab | Có | Có | GitHub, GitLab | Có, phải bật | Có | GitHub | Chưa rõ |
| Kiểm tra lại và resolve thread đã sửa | Có, theo lệnh | Sau khi push | Chưa rõ | Khi có commit mới | Theo dõi finding đã xử lý | Sau khi push | Sau khi push | Chưa rõ |
| Quét secret tích hợp sẵn | Có, gitleaks | Có, Betterleaks | Tính năng GitHub riêng | Chưa rõ | Kiểm tra theo mẫu | Chưa rõ | Có, trong quét bảo mật | Chưa rõ |
| Độ phủ từng file, exit code, SARIF | Có | Status check | Chưa rõ | Chưa rõ | Label | Status check | Status check | Output JSON |
| Lưu trạng thái | Không (marker trong comment) | Phía nhà cung cấp | Chưa rõ | Portal nhà cung cấp | Chưa rõ | Phía nhà cung cấp | Phía nhà cung cấp | Không |
| Mô hình giá | Miễn phí; bạn trả phí model | Theo seat + theo lượng dùng | Gói Copilot + AI credit | Credit theo lượng dùng | Miễn phí; bạn trả phí model | Credit theo lượng dùng | Theo seat | Miễn phí; bạn trả phí model |

**Những điểm reviewloop còn thiếu:** đang ở giai đoạn tiền phát hành, chưa phát hành bản nào; Bitbucket mới ở mức xem
trước; Codex và Cursor còn thử nghiệm; chưa có tích hợp IDE, chat, học từ phản hồi hay dashboard được host sẵn; bạn tự
trả phí model; và cài đặt gồm một job CI cùng các secret, tốn công hơn cài một ứng dụng.

**Khi nào nên chọn công cụ khác:** bạn không muốn cấu hình CI (một ứng dụng như CodeRabbit, Copilot code review, Qodo,
Greptile hoặc Sourcery); bạn dùng Azure DevOps, Gitea hoặc Gerrit; bạn cần chat hoặc review trong IDE; bạn muốn công cụ
học từ phản hồi của nhóm; bạn muốn công cụ mã nguồn mở dùng được với mọi model (PR-Agent); hoặc bạn muốn Claude trả lời
khi được nhắc `@claude` và push bản sửa trên GitHub (Claude Code GitHub Actions). Chi tiết:
[When to pick something else](docs/comparison.md#when-to-pick-something-else).

## Agent

| Agent CLI | Trạng thái | Có sẵn trong image | Thông tin xác thực |
| --- | --- | --- | --- |
| [Claude Code](docs/agents/claude-code.md) | Hỗ trợ (mặc định) | Có | `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, Bedrock, Vertex |
| [Codex](docs/agents/codex.md) | Thử nghiệm | Có | `OPENAI_API_KEY`, `CODEX_AUTH_JSON` |
| [Cursor](docs/agents/cursor.md) | Thử nghiệm | Không (cần image dẫn xuất) | `CURSOR_API_KEY` |

Agent thử nghiệm cần `REVIEWLOOP_EXPERIMENTAL_AGENTS=1`. Cả hai chưa thể bị giới hạn bộ công cụ review chặt như
Claude Code; lý do có trong [ADR 0002](docs/adr/0002-agent-tool-restriction.md).

## Lệnh

Comment trên pull request hoặc merge request:

| Lệnh | Tác dụng |
| --- | --- |
| `/reviewloop review` | Review lại toàn bộ pull request |
| `/reviewloop recheck` | Kiểm tra lại các finding còn mở theo commit và câu trả lời mới; resolve thread đã sửa |
| `/reviewloop help` | Đăng danh sách lệnh |

Chỉ người có quyền ghi, đọc qua API của nền tảng, mới chạy được lệnh. Mọi comment khác kết thúc trong vài giây mà
không gọi agent.

## Cấu hình

reviewloop chạy được mà không cần cấu hình. Muốn đổi hành vi, hãy commit `.reviewloop.yml` lên nhánh đích:

```yaml
version: 1
agent: claude-code        # claude-code | codex | cursor
language: vi              # ngôn ngữ của comment review
fail_on: high             # none | critical | high
paths:
  exclude: ["docs/generated/**"]
```

Mọi khóa cấu hình, danh sách file bị loại, rule của repository, scanner và tracker: [Cấu hình](docs/configuration.md).
File mẫu đầy đủ có chú thích: [`examples/reviewloop.yml`](examples/reviewloop.yml).

## Mô hình bảo mật

- **Agent không bao giờ giữ token VCS hay tracker.** Agent không đăng được gì; reviewloop kiểm tra đầu ra rồi mới đăng.
- **Bản sao làm việc cô lập.** Không remote, không thông tin xác thực git, không hook, không symlink, không cấu hình
  agent lấy từ repository; `.git/config` của checkout CI được gỡ thông tin xác thực trước lượt agent đầu tiên.
- **Môi trường đã làm sạch.** Tiến trình agent chỉ nhận thông tin xác thực model, `PATH`, `HOME` (thư mục dùng một
  lần) và locale; một git guard chỉ cho phép `git log`, `git blame`, `git show` và `git diff`.
- **Dữ liệu không tin cậy chỉ là dữ liệu.** Cấu hình và rule lấy từ nhánh đích; nội dung PR, ticket và câu trả lời tới
  agent dưới dạng file, không bao giờ nằm trong chỉ dẫn của agent.
- **Lệnh cần quyền ghi**, được kiểm tra qua API. Pull request từ fork chỉ được review khi maintainer yêu cầu.
- **Image được pin và ký.** Base image và công cụ được pin, chạy bằng user không phải root, scanner không gọi mạng;
  image phát hành được ký bằng cosign, kèm SBOM và SLSA provenance.

Chi tiết: [docs/security.md](docs/security.md). Báo lỗ hổng một cách riêng tư: [SECURITY.md](SECURITY.md).

## Chạy ngoài cấu hình CI có sẵn

Image `ghcr.io/tpham1467/reviewloop` có sẵn reviewloop, git, gitleaks, opengrep, Claude Code và Codex. Nếu muốn dùng
image runner của riêng bạn:

```bash
pipx install reviewloop-ai
reviewloop init       # ghi .reviewloop.yml mặc định và in đoạn cấu hình CI cho nền tảng của bạn
reviewloop version
```

Agent CLI, cùng gitleaks và opengrep (tùy chọn), phải có trên `PATH`. `reviewloop review --pr N` và
`reviewloop recheck --pr N` chạy lệnh thủ công bên trong một job CI.

## Tài liệu

| Chủ đề | Liên kết |
| --- | --- |
| Tổng quan | [docs/index.md](docs/index.md) |
| Cài đặt theo nền tảng | [GitHub](docs/getting-started/github.md) · [GitLab](docs/getting-started/gitlab.md) · [Bitbucket Cloud](docs/getting-started/bitbucket-cloud.md) · [Bitbucket DC + Jenkins](docs/getting-started/bitbucket-dc-jenkins.md) |
| Cấu hình | [docs/configuration.md](docs/configuration.md) |
| Agent | [Claude Code](docs/agents/claude-code.md) · [Codex](docs/agents/codex.md) · [Cursor](docs/agents/cursor.md) |
| Mô hình bảo mật | [docs/security.md](docs/security.md) |
| Câu hỏi thường gặp | [docs/faq.md](docs/faq.md) |
| So sánh với các công cụ khác | [docs/comparison.md](docs/comparison.md) |
| Quyết định kiến trúc | [docs/adr/](docs/adr/0001-record-architecture-decisions.md) |

## Lộ trình

Đã lên kế hoạch, chưa có:

- **Milestone 1.5:** Bitbucket Cloud và Bitbucket Data Center + Jenkins ra khỏi giai đoạn xem trước; adapter Codex và
  Cursor đầy đủ, bị giới hạn công cụ như Claude Code.
- **Milestone 2:** server tự host tùy chọn, gồm bộ nhận webhook, database và dashboard; cô lập bằng bubblewrap cho các
  agent do server chạy.
- **Các milestone sau:** thêm nền tảng Git, học từ các finding mà nhóm bỏ qua, báo cáo, review SBOM và CVE, cấu hình
  dùng chung giữa nhiều repository, và chế độ nhiều reviewer song song.

## Đóng góp

Mọi đóng góp đều được hoan nghênh. Xem [CONTRIBUTING.md](CONTRIBUTING.md) để biết cách cài đặt và các bước kiểm tra.
Commit theo chuẩn Conventional Commits, và đóng góp được nhận theo
[Thỏa thuận cấp phép cho người đóng góp (CLA)](CLA.md), ký một lần ở pull request đầu tiên theo hướng dẫn trong đó.
Cách ra quyết định của dự án: [GOVERNANCE.md](GOVERNANCE.md).

## Quy tắc ứng xử

Dự án tuân theo [Contributor Covenant](CODE_OF_CONDUCT.md). Khi tham gia, bạn đồng ý tuân thủ quy tắc này.

## Chính sách bảo mật

Đừng mở issue công khai cho lỗ hổng bảo mật. Hãy báo qua
[tính năng báo lỗ hổng riêng tư của GitHub](https://github.com/tpham1467/reviewloop/security/advisories/new); xem
[SECURITY.md](SECURITY.md).

## Giấy phép

reviewloop được cấp phép theo [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only).

reviewloop là dự án độc lập, không liên kết với và không được Anthropic bảo trợ. Claude Code được dùng theo điều khoản
của Anthropic; mỗi người dùng tự cung cấp thông tin xác thực của mình. Các tên sản phẩm khác thuộc về chủ sở hữu tương ứng.

## Lịch sử star

<a href="https://star-history.com/#tpham1467/reviewloop&Date">
  <img alt="Biểu đồ lịch sử star" src="https://api.star-history.com/svg?repos=tpham1467/reviewloop&type=Date" width="600">
</a>
