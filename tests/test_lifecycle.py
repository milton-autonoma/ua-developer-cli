import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from ua_platform.lifecycle import Retirement, validate_plan, service_identity, delete_service, ARN, ACCOUNT, REGION

CFG = {"domain":"logistics","name":"invoices","service":"ua-logistics-invoices-api","environment":"des","source":"synthetic"}
RESOURCE = "ua-des-logistics-invoices-api"

def change(address, before, actions=("delete",)):
    return {"address":address,"mode":"managed","change":{"actions":list(actions),"before":before}}

def plan(*changes):
    return {"resource_changes":list(changes)}

class TestLifecycle(unittest.TestCase):
    def test_context_and_source(self):
        self.assertEqual(service_identity(CFG),(CFG["service"],RESOURCE))
        for invalid in ({**CFG,"environment":"prd"},{**CFG,"source":"rest"},{**CFG,"service":"ua-sunat-api"}):
            with self.assertRaises(SystemExit): service_identity(invalid)
    def test_exact_plan(self):
        ecr={"name":RESOURCE,"arn":f"arn:aws:ecr:{REGION}:{ACCOUNT}:repository/{RESOURCE}"}
        service={"name":RESOURCE,"cluster":"ua-des-api-cluster","id":ARN+"service/ua-des-api-cluster/"+RESOURCE}
        self.assertEqual(validate_plan(plan(change("aws_ecs_service.api",service),change("aws_ecr_repository.api",ecr)),RESOURCE,"infra"),{"aws_ecs_service.api","aws_ecr_repository.api"})
        for invalid in (change("aws_ecr_repository.api",{**ecr,"name":"otro"}), change("aws_s3_bucket.state",{}), change("aws_ecr_repository.api",ecr,("update",))):
            with self.assertRaises(SystemExit): validate_plan(plan(invalid),RESOURCE,"infra")
    def test_exact_iam(self):
        r=RESOURCE+"-github-delivery"
        value={"name":r,"arn":f"arn:aws:iam::{ACCOUNT}:role/ua/factory/des/{r}"}
        self.assertEqual(validate_plan(plan(change("aws_iam_role.github",value)),RESOURCE,"bootstrap"),{"aws_iam_role.github"})
        with self.assertRaises(SystemExit): validate_plan(plan(change("aws_iam_role.github",{**value,"arn":f"arn:aws:iam::{ACCOUNT}:role/factory"})),RESOURCE,"bootstrap")
    def test_confirmation_before_aws(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"ua-service.yaml").write_text(json.dumps(CFG))
            with patch("ua_platform.lifecycle.Retirement") as retirement:
                with self.assertRaises(SystemExit): delete_service(path,"default",True,"wrong")
                with self.assertRaises(SystemExit): delete_service(path,"default",False,None,True)
                retirement.assert_not_called()
    def test_dry_run_no_mutation(self):
        r=Retirement.__new__(Retirement)
        r.repo="owner/test"
        with patch.object(r,"plan",return_value=set()),patch.object(r,"verify_inventory"),patch.object(r,"pause_delivery") as pause,patch.object(r,"apply") as apply,patch("ua_platform.lifecycle.cli.run") as run:
            r.retire(False,False)
            pause.assert_not_called()
            apply.assert_not_called()
            run.assert_not_called()
    def test_deletion_order_and_archive(self):
        r=Retirement.__new__(Retirement)
        r.repo="owner/test"
        r.resource=RESOURCE
        infra={"aws_ecs_service.api","aws_ecs_task_definition.api","aws_ecr_repository.api"}
        bootstrap={"aws_iam_role.github"}
        events=[]
        with patch.object(r,"plan",side_effect=[infra,bootstrap,infra,bootstrap,{"aws_ecs_service.api"},{"aws_ecr_repository.api"},bootstrap]),patch.object(r,"verify_inventory",side_effect=lambda _:events.append("verify")),patch.object(r,"pause_delivery",side_effect=lambda:events.append("pause")),patch.object(r,"apply",side_effect=lambda phase:events.append("apply-"+phase)),patch.object(r,"aws",return_value={}),patch.object(r,"active_tasks",return_value=[]),patch.object(r,"active_definitions",return_value=[]),patch.object(r,"empty_ecr",side_effect=lambda:events.append("empty")),patch("ua_platform.lifecycle.cli.run",side_effect=lambda *a:events.append(a[2])):
            r.retire(True,False)
        self.assertEqual(events,["verify","pause","verify","apply-infra","empty","apply-infra","apply-bootstrap","verify","archive"])
    def test_block_unmanaged(self):
        r=Retirement.__new__(Retirement)
        with patch.object(r,"inventory",return_value={"aws_ecs_service.api"}):
            with self.assertRaises(SystemExit): r.verify_inventory(set())
    def test_block_active_pipeline(self):
        r=Retirement.__new__(Retirement)
        r.repo="owner/test"
        with patch("ua_platform.lifecycle.cli.run"),patch.object(r,"gh_json",side_effect=[{"state":"disabled_manually"},{"total_count":1}]):
            with self.assertRaises(SystemExit): r.pause_delivery()

    def test_remote_delete_without_aws(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)
            (path/"ua-service.yaml").write_text(json.dumps(CFG))
            with patch("ua_platform.lifecycle.request_retirement") as request,patch("ua_platform.lifecycle.Retirement") as retirement:
                delete_service(path,None,True,CFG["service"])
                request.assert_called_once_with(CFG,True,False)
                retirement.assert_not_called()

    def test_factory_preflight_needs_only_git_and_gh(self):
        from ua_platform import cli
        with patch.object(cli.shutil,"which",side_effect=lambda tool: "/bin/"+tool if tool in ("git","gh") else None),patch.object(cli,"capture",side_effect=[json.dumps({"private":True,"default_branch":"main"}),"true","workflow","workflow"]),patch.object(cli,"aws_preflight") as aws:
            cli.factory_preflight()
            aws.assert_not_called()

    def test_public_factory_blocked(self):
        from ua_platform import cli
        with patch.object(cli,"ensure_tools"),patch.object(cli,"capture",return_value=json.dumps({"private":False,"default_branch":"main"})):
            with self.assertRaisesRegex(SystemExit,"privado"): cli.factory_preflight()
