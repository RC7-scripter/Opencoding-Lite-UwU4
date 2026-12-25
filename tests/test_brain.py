import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from features import RichAgent

class T(unittest.TestCase):
    def test_brain(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as s:
            fake = lambda p, b: {"candidates": [{"content": {"role": "model", "parts": [{"text": "plan"}]}}]}
            a = RichAgent(d, lambda *x: True, lambda *x: None, call=fake)
            a.store, a.mcp = Path(s), ([], {})
            (Path(d) / "m.py").write_text("import os\ndef go():\n    eval('1')\n")
            self.assertIn("defines: go", a.tool("project_map", {}))
            self.assertIn("m.py:3: dynamic", a.tool("quality_check", {}))
            a.tool("remember", {"text": "uses os"})
            self.assertIn("uses os", a.extra())
            self.assertEqual(a.tool("consult", {"role": "architect", "job": "x"}), "plan")

unittest.main()
