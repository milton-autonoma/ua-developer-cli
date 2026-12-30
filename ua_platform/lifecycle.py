"""Administrator-only, state-scoped decommissioning of synthetic DES services."""
import base64
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from . import cli

OWNER = "milton-autonoma"
ACCOUNT = "312978400530"
REGION = "us-east-1"
CLUSTER = "ua-des-api-cluster"
BUCKET = "ua-api-iac-tfstate-312978400530-us-east-1"
ARN = f"arn:aws:ecs:{REGION}:{ACCOUNT}:"
INFRA = {"aws_ecs_service.api", "aws_ecs_task_definition.api",
         "aws_cloudwatch_log_group.api", "aws_ecr_repository.api"}
BOOTSTRAP = {"aws_iam_role.github", "aws_iam_role.execution",
             "aws_iam_role_policy.github", "aws_iam_role_policy.execution"}


def fail(message):
    raise SystemExit(message)


def service_identity(cfg):
    if cfg.get("domain") not in cli.CONTEXTS or cfg.get("environment") != "des" or cfg.get("source") != "synthetic":
        fail("El retiro automático está limitado a servicios sintéticos DES.")
    service = "ua-" + cfg["domain"] + "-" + cli.valid(cfg.get("name", "")) + "-api"
    if cfg.get("service") != service:
        fail("Contrato de servicio inconsistente.")
    return service, "ua-des-" + service.removeprefix("ua-")


def validate_plan(plan, resource, phase, target=None):
    """Reject any change outside the eight exact managed resources."""
    allowed = INFRA if phase == "infra" else BOOTSTRAP
    deletes = set()
    for entry in plan.get("resource_changes", []):
        address = entry.get("address")
        change = entry["change"]
        if entry.get("mode") == "data" and change["actions"] in (["read"], ["no-op"]):
            continue
        if address not in allowed:
            fail("State/plan contiene un recurso fuera del alcance: " + str(address))
        if target and address != target and change["actions"] == ["no-op"]:
            continue
        if change["actions"] != ["delete"]:
            fail("El plan no es exclusivamente de eliminación: " + address)
        b = change.get("before") or {}
        if address == "aws_ecs_service.api":
            ok = b.get("name") == resource and b.get("cluster") in (CLUSTER, ARN + "cluster/" + CLUSTER)
            ok = ok and b.get("id") == ARN + "service/" + CLUSTER + "/" + resource
        elif address == "aws_ecs_task_definition.api":
            ok = b.get("family") == resource and re.fullmatch(re.escape(ARN+"task-definition/"+resource+":")+r"[0-9]+", b.get("arn") or "") is not None
        elif address == "aws_ecr_repository.api":
            ok = b.get("name") == resource and b.get("arn") == f"arn:aws:ecr:{REGION}:{ACCOUNT}:repository/{resource}"
        elif address == "aws_cloudwatch_log_group.api":
            ok = b.get("name") == "/ecs/"+resource and (b.get("arn") or "").removesuffix(":*") == f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/ecs/{resource}"
        else:
            role = resource + ("-execution" if address.endswith(".execution") else "-github-delivery")
            if address.startswith("aws_iam_role_policy."):
                policy = "pull-and-log-pilot" if address.endswith(".execution") else "manage-pilot-only"
                ok = b.get("role") == role and b.get("name") == policy
            else:
                ok = b.get("name") == role and b.get("arn") in (
                    f"arn:aws:iam::{ACCOUNT}:role/{role}",
                    f"arn:aws:iam::{ACCOUNT}:role/ua/factory/des/{role}")
        if not ok:
            fail("Identidad AWS distinta a la autorizada: " + address)
        deletes.add(address)
    return deletes


class Retirement:
    def __init__(self, cfg, profile, folder):
        self.service, self.resource = service_identity(cfg)
        self.repo = OWNER + "/" + self.service
        self.env = {k:v for k,v in cli.aws_preflight(profile).items() if not k.startswith("TF_")}
        self.env.update(TF_IN_AUTOMATION="1", TF_WORKSPACE="default",
                        TF_VAR_context=cfg["domain"], TF_VAR_image="bootstrap",
                        TF_VAR_execution_role=f"arn:aws:iam::{ACCOUNT}:role/{self.resource}-execution",
                        TF_VAR_subnets=json.dumps(["subnet-07a1505506dd4134c","subnet-0806ac943efe894d5"]),
                        TF_VAR_security_group="sg-09caa3ebd290caf3e")
        self.folder = folder
        metadata = self.gh_json("repos/"+self.repo)
        self.env["TF_VAR_oidc_subject"] = cli.immutable_oidc_subject(self.repo,metadata)
        remote = self.gh_json("repos/"+self.repo+"/contents/ua-service.yaml?ref=develop")
        remote_cfg = json.loads(base64.b64decode(remote["content"]))
        if service_identity(remote_cfg) != (self.service,self.resource):
            fail("El contrato remoto no coincide.")
        if metadata.get("archived"):
            fail("Repositorio archivado. Requiere revisión administrativa.")
        workflows = self.gh_json("repos/"+self.repo+"/actions/workflows")
        if workflows.get("total_count") != 1 or workflows["workflows"][0]["path"] != ".github/workflows/des.yml":
            fail("Se esperaba exclusivamente el pipeline DES del arquetipo. Revise el repositorio.")
        for phase, template in (("infra","main.tf"),("bootstrap","bootstrap.tf")):
            root = folder / phase
            root.mkdir()
            rendered = (cli.T/template).read_text(encoding="utf8")
            for key,value in {"RESOURCE_NAME":self.resource,"ROLE_PREFIX":self.resource,
                              "OWNER":OWNER,"SERVICE":self.service,"CONTEXT":cfg["domain"]}.items():
                rendered = rendered.replace(key,value)
            (root/"main.tf").write_text(rendered,encoding="utf8")
            args = ["init","-input=false"]
            if phase == "infra":
                args += ["-backend-config=bucket="+BUCKET,
                         "-backend-config=key=des/"+self.service+"/terraform.tfstate",
                         "-backend-config=region="+REGION,"-backend-config=use_lockfile=true",
                         "-backend-config=encrypt=true"]
            self.tf(phase,*args)

    def gh_json(self, path):
        return json.loads(cli.capture("gh","api",path))

    def aws(self,*args,missing=None):
        result = subprocess.run(["aws","--region",REGION,*args,"--output","json"],
                                env=self.env,text=True,capture_output=True)
        if result.returncode:
            if missing and missing in result.stderr:
                return None
            fail("No se pudo verificar/retirar AWS: "+ " ".join(args[:2]) + ". Revise permisos y reintente.")
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def tf(self, phase,*args, capture=False):
        cmd = ["terraform","-chdir="+str(self.folder/phase),*args]
        if capture:
            return cli.capture(*cmd,env=self.env)
        subprocess.run(cmd,env=self.env,check=True)

    def plan(self, phase, target=None):
        args = ["plan","-destroy","-input=false","-out=retire.plan"]
        if target:
            args += ["-target="+target]
        self.tf(phase,*args)
        plan = json.loads(self.tf(phase,"show","-json","retire.plan",capture=True))
        deletes = validate_plan(plan,self.resource,phase,target)
        if target and not deletes.issubset({target}):
            fail("El plan dirigido contiene dependencias adicionales.")
        return deletes

    def apply(self, phase):
        self.tf(phase,"apply","-input=false","retire.plan")

    def active_definitions(self):
        data = self.aws("ecs","list-task-definitions","--family-prefix",self.resource,"--status","ACTIVE")
        return [a for a in data["taskDefinitionArns"] if re.fullmatch(re.escape(ARN+"task-definition/"+self.resource+":")+r"[0-9]+",a)]

    def active_tasks(self):
        result = self.aws("ecs","list-tasks","--cluster",CLUSTER,"--family",self.resource,"--desired-status","RUNNING")
        return result.get("taskArns",[])

    def inventory(self):
        r = self.resource
        found = set()
        ecr = self.aws("ecr","describe-repositories","--repository-names",r,missing="RepositoryNotFoundException")
        if ecr and ecr.get("repositories"): found.add("aws_ecr_repository.api")
        ecs = self.aws("ecs","describe-services","--cluster",CLUSTER,"--services",r)
        if any(s["status"] != "INACTIVE" for s in ecs.get("services",[])): found.add("aws_ecs_service.api")
        logs = self.aws("logs","describe-log-groups","--log-group-name-prefix","/ecs/"+r)
        if any(g["logGroupName"] == "/ecs/"+r for g in logs.get("logGroups",[])): found.add("aws_cloudwatch_log_group.api")
        if self.active_definitions(): found.add("aws_ecs_task_definition.api")
        if self.active_tasks() and "aws_ecs_service.api" not in found:
            fail("Hay tareas ECS independientes activas para la familia. Revise antes de retirar.")
        for suffix, address in (("-execution","execution"),("-github-delivery","github")):
            role = self.aws("iam","get-role","--role-name",r+suffix,missing="NoSuchEntity")
            if role: found.add("aws_iam_role."+address)
        return found

    def verify_inventory(self, managed):
        unmanaged = self.inventory() - managed
        if unmanaged:
            fail("Recursos sin respaldo en el plan Terraform: "+", ".join(sorted(unmanaged))+". No se eliminarán automáticamente.")

    def pause_delivery(self):
        cli.run("gh","variable","set","CD_DES_ENABLED","--repo",self.repo,"--body","false")
        cli.run("gh","workflow","disable","des.yml","--repo",self.repo)
        status = self.gh_json("repos/"+self.repo+"/actions/workflows/des.yml")
        if status.get("state") != "disabled_manually":
            fail("No se verificó la desactivación del pipeline.")
        # Query all nonterminal statuses individually; do not rely on latest 100 runs.
        for state in ("queued","in_progress","waiting","requested","pending"):
            runs = self.gh_json("repos/"+self.repo+"/actions/workflows/des.yml/runs?status="+state+"&per_page=1")
            if runs.get("total_count",0):
                fail("Hay ejecuciones del pipeline pendientes. CD quedó deshabilitado; reintente cuando terminen.")

    def empty_ecr(self):
        data = self.aws("ecr","list-images","--repository-name",self.resource)
        digests = sorted({i["imageDigest"] for i in data.get("imageIds",[])})
        for offset in range(0,len(digests),100):
            images = [{"imageDigest":d} for d in digests[offset:offset+100]]
            result = self.aws("ecr","batch-delete-image","--repository-name",self.resource,"--image-ids",json.dumps(images))
            if result.get("failures"):
                fail("No se vació completamente ECR. Pipeline deshabilitado; revise y reintente.")

    def retire(self, apply, delete_repo):
        infra = self.plan("infra")
        bootstrap = self.plan("bootstrap")
        self.verify_inventory(infra | bootstrap)
        print("Plan DES:",self.repo,sorted(infra|bootstrap),flush=True)
        if not apply:
            print("Solo plan: sin eliminación de AWS ni cambios en GitHub.")
            return
        self.pause_delivery()
        print("CD deshabilitado. El retiro se puede reanudar con el mismo comando.",flush=True)
        infra = self.plan("infra")
        bootstrap = self.plan("bootstrap")
        self.verify_inventory(infra | bootstrap)
        if "aws_ecs_service.api" in infra:
            if self.plan("infra","aws_ecs_service.api"):
                self.apply("infra")
            services = self.aws("ecs","describe-services","--cluster",CLUSTER,"--services",self.resource)
            if any(s["status"] != "INACTIVE" for s in services.get("services",[])):
                self.aws("ecs","wait","services-inactive","--cluster",CLUSTER,"--services",self.resource)
        if self.active_tasks():
            fail("Quedan tareas ECS activas. CD deshabilitado; reintente cuando terminen.")
        if "aws_ecs_task_definition.api" in infra:
            for definition in self.active_definitions():
                self.aws("ecs","deregister-task-definition","--task-definition",definition)
        if "aws_ecr_repository.api" in infra:
            self.empty_ecr()
        if self.plan("infra"):
            self.apply("infra")
        if self.plan("bootstrap"):
            self.apply("bootstrap")
        self.verify_inventory(set())
        # State is retained for audit; never remove the shared bucket or cluster.
        if delete_repo:
            cli.run("gh","repo","delete",self.repo,"--yes")
        else:
            cli.run("gh","repo","archive",self.repo,"--yes")
        print("Retiro DES verificado. Repositorio "+("eliminado" if delete_repo else "archivado")+".",flush=True)


def request_retirement(cfg, apply, delete_repo):
    service,_ = service_identity(cfg)
    workflow="factory-retire-des.yml"
    cli.factory_ready(workflow,"FACTORY_RETIRE_DES_READY")
    request_id=uuid.uuid4().hex
    cli.run("gh","workflow","run",workflow,"--repo",cli.FACTORY_REPO,"--ref","develop",
            "-f","context="+cfg["domain"],"-f","name="+cfg["name"],
            "-f","request_id="+request_id,"-f","apply="+str(apply).lower(),
            "-f","delete_repo="+str(delete_repo).lower())
    print("Solicitud de retiro:",request_id,flush=True)
    for _ in range(30):
        rows=json.loads(cli.capture("gh","run","list","--repo",cli.FACTORY_REPO,"--workflow",workflow,
                      "--branch","develop","--event","workflow_dispatch","--limit","50","--json","displayTitle,databaseId"))
        found=[str(r["databaseId"]) for r in rows if r["displayTitle"]=="UA Factory Retire DES "+request_id]
        if len(found)==1:
            print("Pipeline: https://github.com/"+cli.FACTORY_REPO+"/actions/runs/"+found[0],flush=True)
            print("El retiro requiere autorización de la plataforma. Consulte Actions para ver el resultado.")
            return
        time.sleep(2)
    print("Solicitud enviada. Consulte Actions con el identificador antes de reintentar.")

def delete_service(root: Path, profile=None, apply=False, confirm=None, delete_repo=False):
    cfg = json.loads((root/"ua-service.yaml").read_text(encoding="utf8"))
    service,_ = service_identity(cfg)
    if delete_repo and not apply:
        fail("--delete-repo requiere --apply y --confirm.")
    if apply and confirm != service:
        fail("Confirme el nombre exacto con --confirm "+service)
    if not profile:
        return request_retirement(cfg,apply,delete_repo)
    with tempfile.TemporaryDirectory(prefix="ua-retire-") as temp:
        try:
            Retirement(cfg,profile,Path(temp)).retire(apply,delete_repo)
        except subprocess.CalledProcessError:
            fail("Retiro interrumpido. No recrear el servicio. Revise la etapa y reintente el mismo comando.")

def remote_retire(context,name,apply=False,delete_repo=False):
    """Entry point for the protected central runner, using its temporary OIDC identity."""
    if context not in cli.CONTEXTS:
        fail("Contexto inválido.")
    service=f"ua-{context}-{cli.valid(name)}-api"
    cfg={"domain":context,"name":name,"service":service,"environment":"des","source":"synthetic"}
    repo=OWNER+"/"+service
    prefix=f"arn:aws:iam::{ACCOUNT}:role/ua/factory/des/ua-des-{context}-{name}-api"
    for key,suffix in (("DES_ROLE","-github-delivery"),("EXECUTION_ROLE","-execution")):
        actual=cli.capture("gh","variable","get",key,"--repo",repo,"--json","value","--jq",".value")
        if actual!=prefix+suffix:
            fail("Retiro remoto limitado a servicios aprovisionados por la Factory.")
    with tempfile.TemporaryDirectory(prefix="ua-retire-remote-") as temp:
        Retirement(cfg,None,Path(temp)).retire(apply,delete_repo)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--context",required=True)
    p.add_argument("--name",required=True)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--delete-repo",action="store_true")
    args=p.parse_args()
    if args.delete_repo and not args.apply: fail("delete-repo requiere apply.")
    remote_retire(args.context,args.name,args.apply,args.delete_repo)
