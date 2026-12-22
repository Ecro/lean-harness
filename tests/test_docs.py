"""The two READMEs say the same thing, and the links in the documents lead somewhere."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
READMES = {"README.md", "README.ko.md"}
DOCS = [*sorted(READMES), "CONTRIBUTING.md", "SECURITY.md", "docs/gate.md", "docs/results.md"]
FENCE = re.compile(r"^```.*?^```$", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"\]\(([^)\s]+)\)")
HEADING = re.compile(r"^(#+) (.+)$", re.MULTILINE)


def _read(name: str) -> str:
    return (ROOT / name).read_text("utf-8")


def _prose(text: str) -> str:
    return FENCE.sub("", text)


def _numbers(row: str) -> list[str]:
    # Sorted, because "0 of 6" is "6회 중 0회" in Korean.
    return sorted(re.findall(r"\d+(?:\.\d+)*", row))


def shape(text: str) -> dict[str, object]:
    """What a translation must keep: everything here reads the same in any language."""
    prose = _prose(text)
    return {
        "heading levels": [level for level, _ in HEADING.findall(prose)],
        "code blocks": FENCE.findall(text),
        "inline code": set(re.findall(r"`([^`]+)`", prose)),
        "links": {t for t in LINK.findall(prose) if t not in READMES and not t.startswith("#")},
        "table numbers": [_numbers(row) for row in re.findall(r"^\|.*$", prose, re.MULTILINE)],
    }


def anchors(text: str) -> set[str]:
    """The `#...` targets GitHub makes from a document's headings."""
    titles = (title.lower() for _, title in HEADING.findall(_prose(text)))
    return {re.sub(r"[^\w\- ]", "", title).replace(" ", "-") for title in titles}


def broken_links(name: str, text: str) -> list[str]:
    bad = []
    for target in LINK.findall(_prose(text)):
        if "://" in target:
            continue
        file, _, anchor = target.partition("#")
        path = (ROOT / name).parent / file if file else ROOT / name
        if not path.exists() or (anchor and anchor not in anchors(path.read_text("utf-8"))):
            bad.append(target)
    return bad


@pytest.mark.parametrize("part", list(shape("")))
def test_the_korean_readme_matches_the_english_one(part: str) -> None:
    assert shape(_read("README.ko.md"))[part] == shape(_read("README.md"))[part]


@pytest.mark.parametrize("name", DOCS)
def test_the_links_between_documents_work(name: str) -> None:
    assert broken_links(name, _read(name)) == []


@pytest.mark.parametrize(
    ("part", "old", "new"),
    [
        ("heading levels", "## Limits\n", "### Limits\n"),
        ("code blocks", "lean-harness init\n```", "lean-harness init --dir .\n```"),
        ("inline code", "`lean-harness.check`", "`lean-harness.checks`"),
        ("links", "(docs/results.md)", "(docs/gate.md)"),
        ("table numbers", "70 / 72", "71 / 72"),
    ],
)
def test_a_change_to_one_readme_alone_is_seen(part: str, old: str, new: str) -> None:
    text = _read("README.md")
    assert old in text
    assert shape(text.replace(old, new))[part] != shape(text)[part]


def test_a_link_to_a_missing_file_or_heading_is_seen() -> None:
    good = "[c](docs/gate.md#limits) [d](#limits) [e](https://example.com/none)"
    bad = "[a](docs/none.md) [b](docs/gate.md#none) [f](#none)"
    assert broken_links("README.md", f"{good} {bad}") == [
        "docs/none.md",
        "docs/gate.md#none",
        "#none",
    ]
