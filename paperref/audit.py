"""正文引用抽取与结构审核。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List

from .parser import Document

CITE_RE = re.compile(r"\[(\d+(?:\s*[,，\-–—]\s*\d+)*)\]")
_SPLIT_RE = re.compile(r"\s*[,，]\s*")
_RANGE_RE = re.compile(r"^\s*(\d+)\s*[-–—]\s*(\d+)\s*$")
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


@dataclass
class Citation:
    ref: int
    line: int   # 1-based 行号
    col: int    # 1-based 列号（该引用 `[` 的字符位置）
    raw: str
    prefix: str
    suffix: str


@dataclass
class AuditResult:
    citations: List[Citation] = field(default_factory=list)
    dangling: List[int] = field(default_factory=list)
    uncited: List[int] = field(default_factory=list)
    missing_numbers: List[int] = field(default_factory=list)
    cited_numbers: List[int] = field(default_factory=list)


def expand_citation(inner: str) -> List[int]:
    """把 `1,2,5-7` 这样的引用内容展开成编号列表。"""
    nums: List[int] = []
    for part in _SPLIT_RE.split(inner):
        part = part.strip()
        if not part:
            continue
        m = _RANGE_RE.match(part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a <= b and b - a <= 200:
                nums.extend(range(a, b + 1))
            elif a <= b:
                nums.extend([a, b])
            else:
                nums.extend([a, b])
        elif part.isdigit():
            nums.append(int(part))
    return nums


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _prefix(body: List[str], i: int, col: int, n: int) -> str:
    acc = body[i][:col]
    j = i - 1
    while len(_collapse(acc)) < n and j >= 0:
        if body[j].strip():
            acc = body[j] + " " + acc
        j -= 1
    s = _collapse(acc)
    return s[-n:] if len(s) > n else s


def _suffix(body: List[str], i: int, start: int, n: int) -> str:
    acc = body[i][start:]
    j = i + 1
    while len(_collapse(acc)) < n and j < len(body):
        if body[j].strip():
            acc = acc + " " + body[j]
        j += 1
    s = _collapse(acc)
    return s[:n]


def audit(doc: Document, context: int = 26) -> AuditResult:
    res = AuditResult()
    if context < 0:
        context = 0

    for i, line in enumerate(doc.body_lines):
        if not line or "[" not in line:
            continue
        code_spans = [(m.start(), m.end()) for m in _INLINE_CODE_RE.finditer(line)]
        for m in CITE_RE.finditer(line):
            if any(a <= m.start() < b for a, b in code_spans):
                continue  # 行内代码里的 [n] 不算引用
            nums = expand_citation(m.group(1))
            for n in nums:
                res.citations.append(
                    Citation(
                        ref=n,
                        line=i + 1,
                        col=m.start() + 1,
                        raw=m.group(0),
                        prefix=_prefix(doc.body_lines, i, m.start(), context),
                        suffix=_suffix(doc.body_lines, i, m.end(), context),
                    )
                )

    ref_numbers = {r.number for r in doc.references}
    cited = {c.ref for c in res.citations}
    res.dangling = sorted(cited - ref_numbers)
    res.uncited = sorted(ref_numbers - cited)
    res.cited_numbers = sorted(cited & ref_numbers)
    if ref_numbers:
        lo, hi = min(ref_numbers), max(ref_numbers)
        res.missing_numbers = [n for n in range(lo, hi + 1) if n not in ref_numbers]
    return res
