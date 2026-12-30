import tempfile, subprocess, unittest
from pathlib import Path

class TestCLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def cli(self,*args,ok=True):
        result=subprocess.run(["ua",*args],cwd=self.root,capture_output=True)
        self.assertEqual(result.returncode==0,ok,result.stderr)
        return result.stdout

    def test_invalid(self):
        self.cli("create","../bad","--domain","academic",ok=False)
        self.assertFalse(list(self.root.iterdir()))

    def test_service(self):
        name="ua-academic-students-api"
        self.cli("create","students","--domain","academic")
        d=self.root/name
        for file in ["infra/main.tf",".github/workflows/des.yml","Dockerfile"]:
            self.assertTrue((d/file).is_file())
        main=d/"main.py"
        source=main.read_bytes()+b"\n# custom\n"
        main.write_bytes(source)
        self.cli("add",name,"average")
        self.cli("add",name,"average",ok=False)
        self.assertEqual(main.read_bytes(),source)
        self.assertIn(b"/average",self.cli("list"))
        self.cli("check",name)

    def test_rest(self):
        self.cli("create","students","--domain","academic","--source","rest")
        self.cli("add","ua-academic-students-api","average")
        self.cli("check","ua-academic-students-api")
