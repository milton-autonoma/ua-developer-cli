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

    def test_context(self):
        self.assertIn(b"logistics",self.cli("contexts"))
        self.cli("create","suppliers","--context","logistica")
        d=self.root/"ua-logistics-suppliers-api"
        self.assertIn("/api/v1/logistics/suppliers/{resource_id}/lookup",(d/"ua-service.yaml").read_text())
        self.cli("check",d.name)
        workflow=(d/".github/workflows/des.yml").read_text()
        self.assertIn("CD_DES_ENABLED",workflow)
        self.assertIn("ua-des-logistics-suppliers-api",workflow)
        self.cli("create","x","--domain","unknown",ok=False)

    def test_factory_template(self):
        self.cli("create","invoices","--context","logistics")
        root=self.root/"ua-logistics-invoices-api"
        tf=(root/"bootstrap/main.tf").read_text()
        self.assertIn('repo = "milton-autonoma/ua-logistics-invoices-api"',tf)
        self.assertIn('var.oidc_subject',tf)
        self.assertIn('repo:milton-autonoma@[0-9]+/ua-logistics-invoices-api@[0-9]+:environment:DES',tf)
        self.assertIn("ua-des-logistics-invoices-api-github-delivery",tf)
        self.assertIn("bootstrap/des/ua-logistics-invoices-api/terraform.tfstate",tf)
        self.assertNotIn("RESOURCE_NAME",tf)
        self.cli("create","forbidden","--context","logistics","--source","rest","--deploy",ok=False)
        self.assertFalse((self.root/"ua-logistics-forbidden-api").exists())

    def test_factory_order(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from ua_platform import cli
        import json
        root=cli.create(self.root,"logistics","orders",None)
        events=[]
        def fake_run(*args): events.append(tuple(args))
        def fake_capture(*args,**kwargs):
            if args[:3]==("git","branch","--show-current"): return "develop"
            if args==("git","remote"): return ""
            if args[:3]==("gh","repo","view"): return json.dumps({"nameWithOwner":"milton-autonoma/ua-logistics-orders-api","isPrivate":True})
            raise AssertionError(args)
        with patch.object(cli,"check"),patch.object(cli,"aws_preflight",return_value={}),patch.object(cli.shutil,"which",return_value="available"),patch.object(cli,"run",side_effect=fake_run),patch.object(cli,"capture",side_effect=fake_capture),patch.object(cli.subprocess,"run",return_value=SimpleNamespace(returncode=1,stdout="")),patch.object(cli,"configure_delivery",side_effect=lambda *a:events.append(("configure_delivery",))):
            cli.publish_project(root,"milton-autonoma",True,local_bootstrap=True)
        create_index=next(i for i,x in enumerate(events) if x[:3]==("gh","repo","create"))
        config_index=events.index(("configure_delivery",))
        push_index=next(i for i,x in enumerate(events) if x[:2]==("git","push"))
        self.assertLess(create_index,config_index)
        self.assertLess(config_index,push_index)

    def test_aws_expired_preflight(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from ua_platform import cli
        with patch.object(cli,"ensure_tools"),patch.object(cli.subprocess,"run",return_value=SimpleNamespace(returncode=254,stderr="ExpiredToken",stdout="")):
            with self.assertRaisesRegex(SystemExit,"expiradas"):
                cli.aws_preflight()

    def test_profile_ignores_inherited_credentials(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from ua_platform import cli
        import json,os
        results=[{"Account":"312978400530"},{"AccessKeyId":"test-only","SecretAccessKey":"test-only"}]
        calls=[]
        def fake_run(command,**kwargs):
            calls.append((command,kwargs["env"].copy()))
            return SimpleNamespace(returncode=0,stderr="",stdout=json.dumps(results.pop(0)))
        with patch.object(cli,"ensure_tools"),patch.dict(os.environ,{"AWS_ACCESS_KEY_ID":"expired","AWS_SECRET_ACCESS_KEY":"expired","AWS_SESSION_TOKEN":"expired"}),patch.object(cli.subprocess,"run",side_effect=fake_run):
            env=cli.aws_preflight("default")
        self.assertEqual(calls[0][0][:3],["aws","--profile","default"])
        self.assertNotIn("AWS_SESSION_TOKEN",calls[0][1])
        self.assertNotIn("AWS_ACCESS_KEY_ID",calls[0][1])
        self.assertNotIn("AWS_PROFILE",env)
        self.assertEqual(env["AWS_ACCESS_KEY_ID"],"test-only")

    def test_preflight_before_creation(self):
        from unittest.mock import patch
        from ua_platform import cli
        with patch("sys.argv",["ua","create","orders","--context","logistics","--deploy","--local-bootstrap"]),patch.object(cli,"aws_preflight",side_effect=SystemExit("AWS inválido")),patch.object(cli,"create") as create:
            with self.assertRaisesRegex(SystemExit,"AWS inválido"):
                cli.main()
            create.assert_not_called()

    def test_resume_created_empty_repo(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from ua_platform import cli
        import json
        root=cli.create(self.root,"logistics","invoices",None)
        (root/".git").mkdir()
        repo="milton-autonoma/ua-logistics-invoices-api"
        events=[]
        def fake_capture(*args,**kwargs):
            if args==("git","branch","--show-current"): return "develop"
            if args==("git","remote"): return "origin"
            if args==("git","remote","get-url","origin"): return "https://github.com/"+repo+".git"
            if args[:3]==("gh","repo","view"): return json.dumps({"nameWithOwner":repo,"isPrivate":True})
            raise AssertionError(args)
        with patch.object(cli,"check"),patch.object(cli,"ensure_tools"),patch.object(cli,"aws_preflight",return_value={}),patch.object(cli,"run",side_effect=lambda *args:events.append(args)),patch.object(cli,"capture",side_effect=fake_capture),patch.object(cli.subprocess,"run",return_value=SimpleNamespace(returncode=0,stdout=repo)),patch.object(cli,"configure_delivery",side_effect=lambda *a:events.append(("configure_delivery",))):
            cli.publish_project(root,"milton-autonoma",True,"default")
        self.assertNotIn(("gh","repo","create",repo,"--private"),events)
        self.assertIn(("git","push","-u","origin","develop"),events)
        self.assertLess(events.index(("configure_delivery",)),events.index(("git","push","-u","origin","develop")))

    def test_remote_preflight_before_creation(self):
        from unittest.mock import patch
        from ua_platform import cli
        with patch("sys.argv",["ua","create","orders","--context","logistics","--deploy"]),patch("ua_platform.remote.preflight_create",side_effect=SystemExit("Factory no disponible")),patch.object(cli,"aws_preflight") as aws,patch.object(cli,"create") as create:
            with self.assertRaisesRegex(SystemExit,"Factory no disponible"):
                cli.main()
            aws.assert_not_called()
            create.assert_not_called()

    def test_trusted_factory_render(self):
        from ua_platform.factory import prepare,check_plan
        import json
        p=self.root/"bootstrap"
        self.assertEqual(prepare("logistics","orders","a"*32,p),"ua-logistics-orders-api")
        tf=(p/"main.tf").read_text()
        self.assertIn("permissions_boundary = var.service_boundary_arn",tf)
        self.assertIn("ua-des-logistics-orders-api-execution",tf)
        self.assertIn('repo = "milton-autonoma/ua-logistics-orders-api"',tf)
        with self.assertRaises(SystemExit):
            prepare("bad","orders","a"*32,self.root/"bad")
        plan=self.root/"plan.json"
        plan.write_text(json.dumps({"resource_changes":[{"address":"aws_iam_role.github","change":{"actions":["delete","create"]}}]}))
        with self.assertRaises(SystemExit): check_plan(plan)

    def test_remote_factory_success_and_skip(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from ua_platform import cli
        import json
        cfg={"domain":"logistics","name":"orders","service":"ua-logistics-orders-api"}
        repo="milton-autonoma/"+cfg["service"]
        request="a"*32
        for conclusion in ("success","skipped"):
            responses=[json.dumps([{"displayTitle":"UA Factory DES "+request,"databaseId":123}]),json.dumps({"jobs":[{"name":"provision","conclusion":conclusion}]})]
            with patch.object(cli.uuid,"uuid4",return_value=SimpleNamespace(hex=request)),patch.object(cli,"run"),patch.object(cli,"capture",side_effect=responses),patch.object(cli,"set_delivery_variables") as variables:
                if conclusion=="success":
                    cli.configure_factory(cfg,repo)
                    variables.assert_called_once_with(repo,"arn:aws:iam::312978400530:role/ua/factory/des/ua-des-logistics-orders-api-github-delivery","arn:aws:iam::312978400530:role/ua/factory/des/ua-des-logistics-orders-api-execution")
                else:
                    with self.assertRaises(SystemExit): cli.configure_factory(cfg,repo)
                    variables.assert_not_called()

    def test_immutable_oidc_subject(self):
        from ua_platform.cli import immutable_oidc_subject
        repo="milton-autonoma/ua-logistics-invoices-api"
        metadata={"full_name":repo,"private":True,"owner":{"login":"milton-autonoma","id":324132402},"id":1518669787}
        self.assertEqual(immutable_oidc_subject(repo,metadata),"repo:milton-autonoma@324132402/ua-logistics-invoices-api@1518669787:environment:DES")
        for invalid in ({**metadata,"private":False},{**metadata,"id":"bad"},{**metadata,"full_name":"other/repo"}):
            with self.assertRaises(SystemExit): immutable_oidc_subject(repo,invalid)

