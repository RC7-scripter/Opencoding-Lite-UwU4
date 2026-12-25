import sys, unittest
from pathlib import Path
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent))
import mcp

class T(unittest.TestCase):
    def test_echo(self):
        decls, table = mcp.connect({"d": {"command": [sys.executable, str(here / "fake_mcp.py")]}}, here, print)
        self.assertEqual(decls[0]["name"], "mcp_d_echo")
        self.assertEqual(mcp.call(table["mcp_d_echo"], {"text": "hai"}), "hai")

if __name__ == "__main__":
    unittest.main()
