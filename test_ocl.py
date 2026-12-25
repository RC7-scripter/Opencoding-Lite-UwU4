import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ocl

class T(unittest.TestCase):
    def test_loop_and_guards(self):
        with tempfile.TemporaryDirectory() as d:
            call = {"functionCall": {"name": "write_file", "args": {"path": "a.txt", "content": "hi"}},
                    "thoughtSignature": "sig"}
            replies = iter([[call], [{"text": "done"}]])
            fake = lambda p, b: {"candidates": [{"content": {"role": "model", "parts": next(replies)}}]}
            a = ocl.Agent(d, lambda *x: True, lambda *x: None, call=fake)
            a.ask("go")
            self.assertEqual((Path(d) / "a.txt").read_text(), "hi")
            self.assertEqual(a.history[1]["parts"][0]["thoughtSignature"], "sig")
            with self.assertRaises(ValueError):
                a.path("../x")
            a.approve = lambda *x: False
            self.assertEqual(a.tool("run_shell", {"command": "echo no"}), "Denied by user.")

    def test_rich(self):
        from features import RichAgent
        with tempfile.TemporaryDirectory() as d:
            replies = iter([[{"functionCall": {"name": "write_file", "args": {"path": "b.py", "content": "x=1"}}}],
                            [{"text": "ok"}]])
            fake = lambda p, b: {"candidates": [{"content": {"role": "model", "parts": next(replies)}}]}
            a = RichAgent(d, lambda *x: True, lambda *x: None, call=fake)
            s = tempfile.TemporaryDirectory(); self.addCleanup(s.cleanup); a.store = Path(s.name)
            a.run("make it")
            self.assertEqual(a.tool("grep", {"pattern": "x="}), "b.py:1: x=1")
            a.run("/undo")
            self.assertFalse((Path(d) / "b.py").exists())
            a.run("/plan")
            self.assertEqual(a.tool("run_shell", {"command": "echo"}), "Denied by user.")

if __name__ == "__main__":
    unittest.main()
