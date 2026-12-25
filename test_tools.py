import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ocl, toolbox
from features import RichAgent

class Tools(unittest.TestCase):
    def test_project_check_detects_python_tests(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "tests").mkdir()
            (root / "tests" / "test_sample.py").write_text(
                "import unittest\nclass Sample(unittest.TestCase):\n def test_ok(self): self.assertEqual(2, 1+1)\n"
            )
            a = RichAgent(d, lambda *x: True, lambda *x: None)
            a.mcp = ([], {})
            result = a.tool("project_check", {})
            self.assertIn("Detected check:", result)
            self.assertIn("OK", result)

    def test_counts_and_edits(self):
        with tempfile.TemporaryDirectory() as d:
            a = RichAgent(d, lambda *x: True, lambda *x: None)
            a.mcp = ([], {})
            self.assertGreaterEqual(len(a.tools()), 30)
            self.assertGreaterEqual(len(ocl.skills(a.root)), 30)
            a.undo.append([])
            a.tool("write_file", {"path": "x.py", "content": "a=1\nb=2\n"})
            a.tool("replace_lines", {"path": "x.py", "start": "2", "end": "2", "text": "b=3"})
            a.tool("move_file", {"source": "x.py", "target": "y.py"})
            self.assertEqual((Path(d) / "y.py").read_text(), "a=1\nb=3\n")
            for n in ("tree", "system_info", "current_time", "git_status"):
                self.assertTrue(a.tool(n, {}))
            a.run("/undo")
            self.assertEqual(list(Path(d).iterdir()), [])

if __name__ == "__main__":
    unittest.main()
