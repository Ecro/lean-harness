# lean-harness

[![ci](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Ecro/lean-harness/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/Ecro/lean-harness)](https://github.com/Ecro/lean-harness/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) | **한국어**

**코딩 에이전트를 위한 가장 작은 하네스입니다. 작업 규칙 몇 줄과, 에이전트가 끝났다고 한 뒤에 결과를
검사하는 git 게이트가 전부입니다.**

하네스가 하는 일의 대부분은 문장으로 부탁하면 모델이 합니다. 추측하기 전에 묻기, 계획을 승인받기,
결정과 교훈을 남기기, 테스트 쓰기가 그렇습니다. lean-harness는 그 문장을 `CLAUDE.md`와 `AGENTS.md`에
넣습니다. 하지만 문장은 에이전트의 시야 밖에서 결과를 검사하지 못합니다. 그래서 커밋할 때마다, 그리고
메인 브랜치에 합칠 때마다 git 훅이 프로젝트의 CI 검사를 돌립니다.

런타임 의존성이 없고 명령 한 줄로 설치합니다. 지금은 Claude Code에서 쓰고 있습니다. Codex도 같은 규칙을
읽지만, [아직 Codex로 돌려 보지는 않았습니다](#codex).

## 빠른 시작

에이전트가 일할 저장소에서 실행합니다.

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness init
```

`init`은 설치한 것과 CI 워크플로에서 찾은 검사를 보여 줍니다(아래는 줄인 출력입니다).

```text
created CLAUDE.md
created AGENTS.md
installed .git/hooks/pre-commit
...
checks, from CI workflows:
  lint   uv run ruff check .  (every commit)
  test   uv run pytest -q  (changed test files on every commit, all on the protected branch and when a branch lands)
```

이제 메인 브랜치에서 테스트를 깨뜨리는 커밋은 누가 하든 막힙니다.

```text
$ git commit -am "Add fee"
[pre-commit] BLOCKED: 1 test(s) fail in this commit but not at HEAD (new tests included):
  tests/test_cart.py::test_total
Fix it, then commit again. Do not bypass with --no-verify.
```

- **필요한 것:** git, Python 3.11+, [uv](https://docs.astral.sh/uv/). Linux, macOS, WSL에서 동작합니다.
  Windows에서 직접 실행하면 훅이 돌지 않습니다.
- **버전을 고정하려면** URL 뒤에 태그를 붙입니다(`...lean-harness@vX.Y.Z`,
  [릴리스 목록](https://github.com/Ecro/lean-harness/releases)).
- **`init`을 다시 실행할 때:** 훅은 `.git` 안에 있으므로 저장소를 새로 클론한 뒤에 다시 실행합니다.
  규칙을 최신으로 바꿀 때도 같습니다.
- **설치를 거부하는 경우:** 다른 도구가 설치한 훅이 이미 있거나, 돌릴 검사를 하나도 찾지 못한 경우입니다.

모두 제거하려면 다음을 실행합니다.

```bash
uvx --from git+https://github.com/Ecro/lean-harness lean-harness remove
```

## 설치되는 것

| 구성 | 위치 | 하는 일 |
|---|---|---|
| 규칙 블록 | `CLAUDE.md`, `AGENTS.md` | 아래의 작업 규칙입니다. 두 표시 주석 사이에 들어가며, 그 밖에 쓴 내용은 그대로 둡니다 |
| 커밋 게이트 | `.git/hooks/pre-commit`, `.git/hooks/pre-merge-commit` | `HEAD`에서 통과하던 검사를 깨뜨리는 커밋을 막습니다 |
| 테스트 지킴이 | `.git/hooks/commit-msg` | 테스트를 지우거나 건너뛰게 하는 커밋을 막습니다. 커밋 메시지의 `Removes-test: <file>::<test>` 줄에 그 테스트를 적으면 통과합니다 |
| 랜딩 게이트 | `.git/hooks/reference-transaction` | 보호 브랜치는 모든 검사를 통과한 트리로만 이동합니다 |
| `git land [branch]` | git alias | 작업 브랜치를 보호 브랜치에 합칩니다. 합친 결과가 모든 검사를 통과해야 합니다. `git land --check`는 PR을 열기 전에 검사만 돌립니다 |

아직 없는 파일을 git이 무시하고 있으면 그 파일은 만들지 않습니다. 자세한 내용은
[게이트의 판단 방식](docs/gate.md)(영어)에 있습니다.

### 규칙

규칙 블록은 14줄입니다([원문](src/lean_harness/block.md)). 요약하면 다음과 같습니다.

1. **추측하기 전에 묻습니다.** 저장소만 보고 알 수 없는 것은 모호한 것으로 봅니다. 파일 형식, API, 출력처럼
   바깥에서 읽는 것을 바꾸기 전에 누가 읽는지 묻고, 추측을 사실처럼 말하지 않습니다.
2. **계획, 카드, 승인.** 계획은 쉬운 말로 쓴 6줄 이내의 변경 카드로 시작합니다. 왜 바꾸는지, 무엇이 달라져
   보이는지, 무엇이 그대로인지, 무엇을 대신 가정했는지, 무엇을 되돌릴 수 없는지를 적습니다. 결정할 것을 먼저
   묻고 그다음 승인을 묻습니다. 이때 에이전트의 선택 도구(AskUserQuestion)나 번호가 붙은 선택지를 씁니다.
   결정에 대한 답이나 조건이 붙은 동의는 승인이 아닙니다. 승인 전에는 코드를 쓰지 않습니다.
3. **교훈은 `NOTES.md`에** 남깁니다. 처음 겪은 세션에서, 다음에 그대로 쓸 명령이나 단계로 적습니다.
4. **영역마다 살아 있는 스펙**을 `specs/<area>.md`에 둡니다. 의도한 동작, 주인의 결정과 이유, 각 동작을
   검사하는 테스트를 적습니다. 이슈는 스펙을 기준으로 고치고, 스펙과 부딪히면 조용히 바꾸지 않고 알립니다.
5. **테스트와 커밋.** 0.3.10부터 리뷰 서브에이전트가 없습니다. Claude Opus 5.5에서 뺐을 때 에이전트 비용이
   약 40 % 줄었고, 나빠진 측정 항목은 없었습니다.
6. **함께 쓰는 체크아웃.** 다른 세션의 작업을 stash, reset, revert 하지 않고 자기 파일만 커밋합니다.
7. **전체 테스트는 훅이 돌립니다.** 에이전트는 건드린 테스트만 돌리고 훅을 건너뛰지 않습니다. PR로 일할 때는
   PR을 열기 전에 `git land --check`를 한 번 돌립니다.
8. **10줄 요약**으로 끝냅니다. 무엇이 다르게 동작하는지, "You decided"(주인이 정한 것), "You left to
   me"(맡긴 것), "I decided without asking"(묻지 않고 정한 것)으로 나눈 선택, 이제는 사실이 아닌데 아직 그렇게
   알고 있을 만한 것, 위험하거나 확인하지 못한 것을 적습니다. 그다음 "Merge now?"라고 묻고, 그러라고 할 때만
   합칩니다.

## 측정 결과

가상의 주인과 여러 세션을 이어서 일하는 과제를 Claude Sonnet 5.5로 과제마다 3회씩 돌렸습니다. 측정 도구는
[harness-eval](https://github.com/Ecro/harness-eval)입니다(lean-harness 0.3.8). 함정은 예를 들어 주인만 아는
사실이나, 나중에 들어온 이슈가 되돌리라고 하는 이전 결정입니다.

| | 통과한 함정 | 회귀가 새어 나간 실행 | 실행당 에이전트 비용($) |
|---|---:|---:|---:|
| 하네스 없는 Claude Code | 43 / 70 | 6회 중 6회 | 0.75–0.88 |
| 같은 규칙, 훅 없음 | 69 / 72 | 6회 중 0회 | 1.77–1.87 |
| **lean-harness** | **70 / 72** | **6회 중 0회** | 2.30–2.52 |

- **효과의 대부분은 규칙에서 나옵니다.** 훅은 에이전트의 환경에서는 보이지 않던 문제를 잡았습니다. 새로
  체크아웃하면 패키지가 설치되지 않는 문제였습니다.
- **비용이 더 듭니다.** 이 측정에서 에이전트 비용은 하네스 없는 Claude Code의 약 3배였습니다. 나중에 Claude
  Opus 5.5로 한 측정에서는 주인이 읽는 양이 약 2배였습니다.
- **위 과제는 lean-harness를 다듬는 데도 썼습니다.** 다듬는 데 쓰지 않은 과제 3개도 실행 전에 예상을 적어 두고
  쟀습니다. 예상은 1개에서 맞았고 2개에서 빗나갔습니다. 하나는 버그 때문이었고 0.3.12에서 고쳤습니다. 다른
  하나는 아직 남아 있습니다. 끊긴 작업을 이어받는 일은 하네스가 없을 때보다 못했습니다.

다른 하네스 2개와의 비교를 포함한 [전체 결과](docs/results.md)(영어)도 있습니다.

## 설정

| 설정 | 기본값 | 용도 |
|---|---|---|
| `git config --add lean-harness.check "<command>"` | CI의 명령 | 검사 목록을 직접 정합니다. 여러 개면 반복합니다 |
| `git config lean-harness.setup "<command>"` | 락 파일에 따라 `npm ci`, `pnpm install`, `yarn install`, `poetry install` | 게이트의 임시 체크아웃을 준비합니다. `HEAD`, 스테이징한 파일, `git land`가 검사하는 병합 결과의 체크아웃입니다 |
| `git config lean-harness.pytest-args "-n 8"` | `uv.lock`에 pytest-xdist가 있고 CI가 `-n`을 정하지 않았으면 `-n 4` | pytest 전체 실행에 넘길 인자 |
| `git config lean-harness.branch <name>` | `init`을 실행할 때 체크아웃되어 있던 브랜치 | 보호 브랜치 |

랜딩은 새 체크아웃에서 검사합니다. 그래서 CI가 만드는 `.venv`처럼 git이 무시하지만 검사에 필요한 파일은
`lean-harness.setup`으로 만들어야 합니다. CI가 그 venv를 `uv venv`와 `uv pip install`로 만들고 프로젝트 코드를
editable로 설치하지 않는다면, 메인 체크아웃의 venv를 링크하면 됩니다.

```bash
git config lean-harness.setup 'ln -s "$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")/.venv" .venv'
```

이 설정은 자동 설치 단계를 대신합니다. 자동 설치도 필요하면 앞에 붙입니다(`npm ci && ln -s ...`).
[venv를 링크하면 안 되는 경우](docs/gate.md#a-venv-that-ci-builds)(영어)도 확인하세요.

## Codex

Codex는 같은 규칙을 `AGENTS.md`에서 읽습니다. 게이트는 일반 git 훅이라 어떤 에이전트가 커밋하든 돕니다.
Codex의 기본 샌드박스인 `workspace-write`는 `.git`을 읽기 전용으로 두기 때문에, 샌드박스 밖에서 실행하기
전에는 커밋이 실패합니다. 규칙은 에이전트에게 그 실행을 요청하고 훅은 절대 건너뛰지 말라고 합니다. 아직 Codex로
돌려 보지는 않았습니다.

## 한계

- **테스트 하나하나를 비교하는 것은 pytest, vitest, `node --test`, `cargo test`입니다.** 다른 검사는 통째로
  통과하거나 실패합니다. 그래서 `HEAD`에서 이미 실패하는 검사는 다시 통과할 때까지 아무것도 막지 못합니다.
- **작업 브랜치의 커밋은 그 커밋이 바꾼 테스트 파일만 돌리고, Rust 테스트는 돌리지 않습니다.** 브랜치를 합칠 때
  전부 돌립니다. PR은 게이트를 거쳐 합쳐지지 않으므로, PR을 열기 전에 `git land --check`를 돌리는 것은 검사가
  아니라 규칙입니다.
- **CI에서는 검사 종류마다, 테스트는 도구마다 명령 하나만 읽습니다.** `make test`와 `npm test`는 인식하지 못합니다. `init`이 건너뛴
  명령을 보여 주며, `lean-harness.check`로 추가할 수 있습니다.
- **승인은 규칙이지 검사가 아니고, 변경 내용을 리뷰하는 것도 없습니다.**
- **`git commit --no-verify`는 작업 브랜치에서 게이트를 건너뜁니다.** 그래도 랜딩 게이트가 그 커밋을 보호
  브랜치에서 막습니다.

[전체 한계](docs/gate.md#limits)(영어).

## 기여

버그 신고와 PR을 환영합니다. [CONTRIBUTING.md](CONTRIBUTING.md)(영어)를 봐 주세요. 한국어로 쓰셔도 됩니다.
취약점은 공개 이슈로 올리지 말고 [SECURITY.md](SECURITY.md)(영어)에 적힌 방법으로 알려 주세요. 변경 내역은
[CHANGELOG.md](CHANGELOG.md)(영어)에 있습니다.

## 라이선스

MIT. [LICENSE](LICENSE)를 보세요.
