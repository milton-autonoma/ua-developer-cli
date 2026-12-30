"""Trusted DES factory input and plan validation. No credentials from callers."""
import argparse
import json
import re
import sys
from pathlib import Path
from .cli import T, CONTEXTS, valid, immutable_oidc_subject

OWNER="milton-autonoma"
ADDRESSES={"aws_iam_role.execution","aws_iam_role.github","aws_iam_role_policy.execution","aws_iam_role_policy.github"}

def prepare(context,name,request_id,output):
    if context not in CONTEXTS or not re.fullmatch("[0-9a-f]{32}",request_id):
        raise SystemExit("Solicitud o contexto inválido.")
    name=valid(name)
    service=f"ua-{context}-{name}-api"
    resource=f"ua-des-{context}-{name}-api"
    if len(resource+"-github-delivery")>64:
        raise SystemExit("Nombre demasiado largo para IAM.")
    rendered=(T/"bootstrap.tf").read_text(encoding="utf8")
    for key,value in {"RESOURCE_NAME":resource,"ROLE_PREFIX":resource,"OWNER":OWNER,"SERVICE":service,"CONTEXT":context}.items():
        rendered=rendered.replace(key,value)
    output.mkdir(parents=True,exist_ok=False)
    (output/"main.tf").write_text(rendered,encoding="utf8")
    return service

def check_plan(path):
    plan=json.loads(path.read_text())
    for change in plan.get("resource_changes",[]):
        actions=change["change"]["actions"]
        if actions in (["read"],["no-op"]): continue
        if change["address"] not in ADDRESSES or actions != ["create"]:
            raise SystemExit("Plan fuera del alcance de creación IAM.")
    print("Bootstrap plan verificado.")

def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("prepare")
    for k in ["context","name","request-id"]: a.add_argument("--"+k,required=True)
    a.add_argument("--output",type=Path,required=True)
    b=sub.add_parser("check-plan"); b.add_argument("path",type=Path)
    oidc=sub.add_parser("oidc-subject"); oidc.add_argument("--repo",required=True)
    args=p.parse_args()
    if args.cmd=="prepare": print(prepare(args.context,args.name,args.request_id,args.output))
    elif args.cmd=="oidc-subject": print(immutable_oidc_subject(args.repo,json.load(sys.stdin)))
    else: check_plan(args.path)

if __name__=="__main__": main()
