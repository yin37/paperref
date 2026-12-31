"""Markdown 论文的参考文献解析。

约定（MVP 版）：
- 用一行 `## 参考文献`（或 References / Bibliography）标出文献表；
- 文献表条目以 `[n]` 开头（可带 `- ` / `* ` 列表符号）；
- 文献表之后的第一个 Markdown 标题即视为文献表结束。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class ParseError(ValueError):
    """文档结构不符合预期。"""


REF_HEADING_RE = re.compile(
    r"^\s{0,3}(?:#{1,6}\s*)?(?:\*\*)?(?:参考文献|References?|Bibliography)(?:\*\*)?\s*[：:]?\s*$",
    re.IGNORECASE,
)
REF_ENTRY_RE = re.compile(r"^\s{0,3}(?:[-*+]\s+)?\[(\d+)\]\s*(.*\S)\s*$")
CODE_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s,;)\]}<>\"']+", re.IGNORECASE)


@dataclass
class Reference:
    number: int
    text: str
    line: int  # 1-based


@dataclass
class Document:
    path: str
    lines: List[str]
    ref_heading_line: Optional[int]
    body_lines: List[str]  # 与 lines 等长；文献表与代码块内容置空
    references: List[Reference]
    duplicate_numbers: List[int] = field(default_factory=list)

    def ref_map(self) -> Dict[int, Reference]:
        out: Dict[int, Reference] = {}
        for r in self.references:
            if r.number not in out:
                out[r.number] = r
        return out


def _blank_fenced_code(lines: List[str]) -> List[str]:
    out: List[str] = []
    in_fence = False
    for line in lines:
        if CODE_FENCE_RE.match(line):
            in_fence = not in_fence
            out.append("")
        elif in_fence:
            out.append("")
        else:
            out.append(line)
    return out


def find_doi(text: str) -> Optional[str]:
    """从文献条目里抽出 DOI；去掉尾部的标点。"""
    m = DOI_RE.search(text)
    if not m:
        return None
    doi = m.group(0).rstrip(".,;:)]}>")
    return doi


def parse_document(path: str, text: str) -> Document:
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines:
        raise ParseError("文件是空的。")
    code_blank = _blank_fenced_code(lines)

    heading_idx: Optional[int] = None
    for i, line in enumerate(lines):
        if REF_HEADING_RE.match(line):
            heading_idx = i
            break
    if heading_idx is None:
        raise ParseError("找不到参考文献标题行（例如 `## 参考文献`）。")

    body_lines = code_blank[:heading_idx] + [""] * (len(lines) - heading_idx)

    references: List[Reference] = []
    seen: set = set()
    duplicates: List[int] = []
    i = heading_idx + 1
    while i < len(lines):
        line = lines[i]
        if re.match(r"^\s{0,3}#{1,6}\s", line):
            break
        m = REF_ENTRY_RE.match(line)
        if m:
            number = int(m.group(1))
            if number in seen:
                duplicates.append(number)
            seen.add(number)
            references.append(Reference(number, m.group(2).strip(), i + 1))
        elif line.strip() and references and not line.lstrip().startswith(("|", "```", "~~~")):
            # 折行：接到上一條文献条目后
            references[-1].text = references[-1].text + " " + line.strip()
        i += 1

    if not references:
        raise ParseError("参考文献标题下没有找到 `[n]` 形式的条目。")

    return Document(
        path=path,
        lines=lines,
        ref_heading_line=heading_idx + 1,
        body_lines=body_lines,
        references=references,
        duplicate_numbers=duplicates,
    )


def load(path: str) -> Document:
    with open(path, "r", encoding="utf-8-sig") as f:
        text = f.read()
    return parse_document(path, text)
