import contextlib
import io
import json
import os
import tempfile
import unittest

from paperref.cli import main

GOOD = """# T

正文见[1]。

## 参考文献

[1] A
"""

BAD = """# T

正文见[1]，引了不存在的[9]。

## 参考文献

[1] A
[2] B
"""


def run(argv):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def write(self, text):
        f = tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".md", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_clean_exit_0(self):
        code, out, _ = run(["check", self.write(GOOD)])
        self.assertEqual(code, 0)
        self.assertIn("悬空引用: 0", out)
        self.assertIn("列而未用: 0", out)

    def test_dangling_exit_1(self):
        code, out, _ = run(["check", self.write(BAD)])
        self.assertEqual(code, 1)
        self.assertIn("悬空引用", out)
        self.assertIn("[9]", out)

    def test_json_output(self):
        code, out, _ = run(["check", self.write(BAD), "--json"])
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["dangling"], [9])
        self.assertEqual(data["uncited"], [2])
        self.assertEqual(data["citation_count"], 2)
        self.assertEqual(data["citations"][0]["ref"], 1)

    def test_csv_output(self):
        path = self.write(BAD)
        csv_path = path + ".csv"
        self.addCleanup(lambda: os.path.exists(csv_path) and os.unlink(csv_path))
        code, out, _ = run(["check", path, "--csv", csv_path])
        self.assertEqual(code, 1)
        with open(csv_path, encoding="utf-8-sig") as f:
            text = f.read()
        self.assertIn("文献编号", text)
        self.assertIn("9", text)

    def test_missing_file_exit_2(self):
        code, out, err = run(["check", "no-such-file-xyz.md"])
        self.assertEqual(code, 2)
        self.assertIn("paperref:", err)


if __name__ == "__main__":
    unittest.main()
