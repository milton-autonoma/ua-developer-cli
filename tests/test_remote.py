import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
from ua_platform import remote,cli

class TestPythonOnly(unittest.TestCase):
    def test_doctor_without_external_tools(self):
        client=Mock()
        client.api.return_value={"login":"developer"}
        with patch.object(remote,"GitHub",return_value=client),patch.object(cli.shutil,"which",return_value=None),patch.object(cli,"run") as run,patch.object(cli,"aws_preflight") as aws:
            remote.doctor()
            run.assert_not_called()
            aws.assert_not_called()
            self.assertEqual(client.ready.call_count,2)

    def test_rest_dispatch_no_subprocess(self):
        gh=remote.GitHub("dummy")
        with patch.object(gh,"api",side_effect=[{},{"workflow_runs":[{"display_title":"UA Factory Create DES "+"a"*32,"html_url":"https://github.com/owner/repo/actions/runs/1"}]}]) as api,patch.object(remote.uuid,"uuid4",return_value=Mock(hex="a"*32)),patch.object(cli,"run") as run:
            gh.request(remote.CREATE_WORKFLOW,{"name":"invoices"},"UA Factory Create DES ")
            self.assertEqual(api.call_args_list[0].args[1],"POST")
            self.assertEqual(api.call_args_list[0].args[2]["ref"],"develop")
            run.assert_not_called()

    def test_publish_certified_scaffold_no_git(self):
        with TemporaryDirectory() as tmp:
            root=cli.create(Path(tmp),"logistics","invoices","lookup")
            gh=Mock()
            with patch.object(cli,"check"),patch.object(cli,"run") as run,patch.object(cli.shutil,"which",return_value=None):
                remote.publish(root,"milton-autonoma",True,gh)
                run.assert_not_called()
                self.assertEqual(gh.request.call_args.args[1]["deploy"],"true")
            (root/"main.py").write_text("# user change")
            with self.assertRaisesRegex(SystemExit,"difiere"):
                remote.publish(root,"milton-autonoma",True,gh)

    def test_private_gate(self):
        gh=remote.GitHub("dummy")
        with patch.object(gh,"api",return_value={"private":False}):
            with self.assertRaisesRegex(SystemExit,"privado"):
                gh.ready(remote.CREATE_WORKFLOW,"FACTORY_CREATE_DES_READY")

    def test_no_cli_auth_token_in_errors(self):
        gh=remote.GitHub("dummy")
        with patch.object(remote,"_json_request",return_value={}) as request:
            gh.api("/user")
            self.assertEqual(request.call_args.args[2]["Authorization"],"Bearer dummy")
            self.assertEqual(request.call_args.args[0],"https://api.github.com/user")
