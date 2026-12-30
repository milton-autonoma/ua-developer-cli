"""UA Developer Platform - CLI piloto DES."""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, webbrowser, threading, time
from pathlib import Path

T = Path(__file__).resolve().parent / "templates"
CONTEXTS = {
    "academic": ("Académico", "student_id", "grades"),
    "logistics": ("Logística", "resource_id", "lookup"),
    "ddyge": ("DDYGE", "resource_id", "lookup"),
    "admissions": ("Admisión", "resource_id", "lookup"),
    "finance": ("Finanzas", "student_id", "lookup"),
    "integrations": ("Integraciones", "resource_id", "lookup"),
    "dti": ("DTI", "resource_id", "lookup"),
}
ALIASES = {"academico":"academic", "logistica":"logistics", "admission":"admissions", "admision":"admissions", "finanzas":"finance", "integraciones":"integrations"}

def show_contexts():
    for key, (label, _, _) in CONTEXTS.items():
        print(f"{key:14} {label}")

def choose_context(value):
    if not value:
        if not sys.stdin.isatty():
            raise SystemExit("Indique --domain. Consulte ua contexts.")
        show_contexts()
        value = input("Contexto: ").strip()
    value = ALIASES.get(value.lower(),value.lower())
    if value not in CONTEXTS:
        raise SystemExit("Contexto desconocido. Consulte ua contexts.")
    return value

def run(*args):
    subprocess.run(args, check=True)

def valid(s):
    if not re.fullmatch("[a-z][a-z0-9]*(?:-[a-z0-9]+)*", s) or len(s)>24:
        raise SystemExit("Nombre inválido. Use minúsculas ASCII, números y guiones, máximo 24.")
    return s

def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,indent=2)+"\n")
    os.replace(tmp,path)

def add(root, cfg, op):
    op=valid(op)
    param=cfg.get("resource_parameter","student_id")
    route="/api/v1/"+cfg["domain"]+"/"+cfg["name"]+"/{"+param+"}/"+op
    target=root/("op_"+op.replace("-","_")+".py")
    if route in cfg["routes"] or target.exists():
        raise SystemExit("Operación existente. Sin cambios.")
    sample={"grades":[{"course":"Matemática","grade":18},{"course":"Comunicación","grade":16}],
            "average":{"average":17},"schedule":[{"day":"lunes","hour":"09:00"}]}.get(op,{"example":op})
    code=(T/("rest.py" if cfg["source"]=="rest" else "op.py")).read_text(encoding="utf8").replace("student_id",param).replace("ROUTE",route).replace("OPERATION",op.replace("-","_")).replace("SAMPLE",repr(sample))
    with target.open("x",encoding="utf8") as f:
        f.write(code)
    cfg["routes"].append(route)
    write(root/"ua-service.yaml",cfg)

def create(folder,domain,name,op,source="synthetic"):
    domain=choose_context(domain)
    label,param,default_op=CONTEXTS[domain]
    op=op or default_op
    service="ua-"+valid(domain)+"-"+valid(name)+"-api"
    if len("ua-des-"+service.removeprefix("ua-")) + len("-github-delivery") > 64:
        raise SystemExit("Nombre demasiado largo para IAM. Acorte el nombre del servicio.")
    root=folder/service
    if root.exists():
        raise SystemExit("Servicio existente. Use add o check.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        d=Path(tmp)/service
        (d/".github/workflows").mkdir(parents=True)
        (d/"infra").mkdir()
        (d/"bootstrap").mkdir()
        resource_name="ua-des-"+service.removeprefix("ua-")
        rendered=(T/"bootstrap.tf").read_text(encoding="utf8").replace("RESOURCE_NAME",resource_name).replace("ROLE_PREFIX",resource_name).replace("OWNER","milton-autonoma").replace("SERVICE",service).replace("CONTEXT",domain)
        (d/"bootstrap/main.tf").write_text(rendered,encoding="utf8")
        (d/"bootstrap/.gitignore").write_text(".terraform/\n*.plan\n*.tfstate*\n")
        for f in ["main.py","check.py","requirements.txt","Dockerfile","infra/main.tf",".github/workflows/des.yml"]:
            (d/f).write_text((T/("rest_check.py" if source=="rest" and f=="check.py" else Path(f).name)).read_text(encoding="utf8").replace("RESOURCE_NAME","ua-des-"+service.removeprefix("ua-")).replace("SERVICE",service).replace("CONTEXT",domain).replace("student_id",param),encoding="utf8")
        (d/".gitignore").write_text(".venv/\n__pycache__/\n.env*\n.terraform/\n*.tfstate*\n*.tfvars\n*.plan\n")
        (d/".dockerignore").write_text("*\n!requirements.txt\n!main.py\n!op_*.py\n")
        add(d,dict(apiVersion="ua/v1alpha1",service=service,domain=domain,name=name,environment="des",source=source,context=label,resource_parameter=param,routes=[]),op)
        d.rename(root)
    print("CREADO",root,flush=True)
    return root

def check(root,serve=False):
    os.chdir(root)
    py=Path(".venv/Scripts/python.exe" if os.name=="nt" else ".venv/bin/python")
    if not os.getenv("UA_USE_CURRENT"):
        if not py.exists():
            run(sys.executable,"-m","venv",".venv")
        run(str(py),"-m","pip","install","-q","-r","requirements.txt")
    else:
        py=sys.executable
    run(str(py),"check.py")
    if serve:
        print("Swagger http://127.0.0.1:8080/docs",flush=True)
        if not os.getenv("UA_NO_BROWSER"):
            threading.Timer(1.5,webbrowser.open,args=["http://127.0.0.1:8080/docs"]).start()
        run(str(py),"-m","uvicorn","main:app","--port","8080","--no-access-log","--no-use-colors")

def capture(*args, **kwargs):
    return subprocess.check_output(args,text=True,**kwargs).strip()

def configure_delivery(root, cfg, repo):
    # Export into the Terraform child environment only, never to GitHub or disk.
    identity=json.loads(capture("aws","sts","get-caller-identity"))
    if identity.get("Account")!="312978400530":
        raise SystemExit("La cuenta AWS no corresponde a DES UA.")
    creds=json.loads(capture("aws","configure","export-credentials","--format","process"))
    env=os.environ.copy()
    env.update(AWS_ACCESS_KEY_ID=creds["AccessKeyId"],AWS_SECRET_ACCESS_KEY=creds["SecretAccessKey"],AWS_REGION="us-east-1",AWS_DEFAULT_REGION="us-east-1")
    if creds.get("SessionToken"): env["AWS_SESSION_TOKEN"]=creds["SessionToken"]
    else: env.pop("AWS_SESSION_TOKEN",None)
    del creds
    tf=["terraform","-chdir="+str(root/"bootstrap")]
    def terraform(*args):
        subprocess.run([*tf,*args],env=env,check=True)
    def output(*args):
        return capture(*tf,*args,env=env)
    terraform("init","-input=false")
    terraform("plan","-input=false","-out=bootstrap.plan")
    plan=json.loads(output("show","-json","bootstrap.plan"))
    allowed={"aws_iam_role.execution","aws_iam_role.github","aws_iam_role_policy.execution","aws_iam_role_policy.github"}
    for change in plan.get("resource_changes",[]):
        actions=change["change"]["actions"]
        if actions in (["no-op"],["read"]): continue
        if change["address"] not in allowed or actions != ["create"]:
            raise SystemExit("Bootstrap contiene cambios fuera del alcance de creación. Revise el plan.")
    terraform("apply","-input=false","bootstrap.plan")
    values={"DES_ROLE":output("output","-raw","des_role"),"EXECUTION_ROLE":output("output","-raw","execution_role"),
            "SUBNETS_JSON":json.dumps(["subnet-07a1505506dd4134c","subnet-0806ac943efe894d5"]),
            "SECURITY_GROUP":"sg-09caa3ebd290caf3e","STATE_BUCKET":"ua-api-iac-tfstate-312978400530-us-east-1"}
    for key,value in values.items():
        subprocess.run(["gh","variable","set",key,"--repo",repo],input=value,text=True,check=True)
    subprocess.run(["gh","variable","set","CD_DES_ENABLED","--repo",repo,"--body","true"],check=True)

def publish_project(root, owner, delivery=False):
    root=root.resolve()
    cfg=json.loads((root/"ua-service.yaml").read_text())
    repo=valid(owner)+"/"+cfg["service"]
    if delivery and (owner!="milton-autonoma" or cfg.get("source")!="synthetic" or not (root/"bootstrap/main.tf").is_file()):
        raise SystemExit("Entrega automática limitada a proyectos sintéticos nuevos de milton-autonoma.")
    for tool in (["git","gh","aws","terraform"] if delivery else ["git","gh"]):
        if not shutil.which(tool): raise SystemExit(f"Instale {tool} para continuar.")
    check(root)
    run("gh","auth","status")
    if not (root/".git").exists():
        run("git","init","-b","develop")
        run("git","add","--","main.py","op_*.py","requirements.txt","check.py","Dockerfile",".gitignore",".dockerignore","ua-service.yaml","infra/main.tf",".github/workflows/des.yml",*(["bootstrap/main.tf","bootstrap/.gitignore"] if (root/"bootstrap/main.tf").exists() else []))
        run("git","commit","-m","feat: proyecto UA DES")
    if capture("git","branch","--show-current")!="develop":
        raise SystemExit("Use la rama develop.")
    # A marker identifies repositories created by this workflow for retries.
    marker=subprocess.run(["git","config","--local","--get","ua.factoryRepo"],capture_output=True,text=True)
    if marker.returncode:
        remotes=capture("git","remote")
        if remotes: raise SystemExit("Existe un remoto previo; no se modificará.")
        run("gh","repo","create",repo,"--private")
        run("git","config","--local","ua.factoryRepo",repo)
    elif marker.stdout.strip()!=repo:
        raise SystemExit("El repositorio registrado no coincide.")
    info=json.loads(capture("gh","repo","view",repo,"--json","nameWithOwner,isPrivate"))
    if info["nameWithOwner"].lower()!=repo.lower() or not info["isPrivate"]:
        raise SystemExit("Repositorio no coincide o no es privado.")
    url="https://github.com/"+repo+".git"
    remotes=capture("git","remote")
    if not remotes: run("git","remote","add","origin",url)
    elif capture("git","remote","get-url","origin")!=url:
        raise SystemExit("Origen inesperado.")
    if delivery:
        configure_delivery(root,cfg,repo)
    run("git","push","-u","origin","develop")
    print("Pipeline:", "https://github.com/"+repo+"/actions")

def main():
    p=argparse.ArgumentParser(prog="ua",description=__doc__)
    p.add_argument("--version",action="version",version="ua 0.2.3")
    sub=p.add_subparsers(dest="cmd",required=True)
    for cmd in ["create","add","check","serve","publish","demo","list","contexts","deploy"]:
        s=sub.add_parser(cmd)
        if cmd=="create":
            s.add_argument("name")
            s.add_argument("--domain","--context",dest="domain")
            s.add_argument("--operation")
            s.add_argument("--source",choices=["synthetic","rest"],default="synthetic")
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--publish",action="store_true")
            s.add_argument("--deploy",action="store_true",help="Aprovisionar roles y habilitar CD DES; genera costos ECS")
        elif cmd not in ["demo","list","contexts"]:
            s.add_argument("service",type=Path)
        if cmd=="add": s.add_argument("operation")
        if cmd=="publish":
            s.add_argument("--owner",required=True)
            s.add_argument("--deploy",action="store_true")
        if cmd=="deploy":
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--env",choices=["des"],default="des")
    a=p.parse_args()
    if a.cmd=="create":
        if a.deploy and (a.owner!="milton-autonoma" or a.source!="synthetic"):
            p.error("--deploy solo permite servicios sintéticos en milton-autonoma")
        d=create(Path.cwd(),a.domain,a.name,a.operation,a.source)
        if a.publish or a.deploy: publish_project(d,a.owner,a.deploy)
    elif a.cmd=="contexts": show_contexts()
    elif a.cmd=="list":
        for f in Path.cwd().glob("ua-*/ua-service.yaml"):
            cfg=json.loads(f.read_text())
            print(cfg["service"],*cfg["routes"],sep="\n  ")
    elif a.cmd=="demo":
        folder=Path("piloto")
        folder.mkdir(exist_ok=True)
        d=folder/"ua-academic-students-api"
        if not d.exists():
            create(folder,"academic","students","grades")
        cfg=json.loads((d/"ua-service.yaml").read_text())
        if not any(r.endswith("/average") for r in cfg["routes"]):
            add(d,cfg,"average")
        check(d,True)
    else:
        d=a.service.resolve()
        cfg=json.loads((d/"ua-service.yaml").read_text())
        if a.cmd=="add": add(d,cfg,a.operation)
        elif a.cmd=="deploy":
            if cfg.get("source") != "synthetic":
                raise SystemExit("CD del piloto disponible solo para servicios sintéticos.")
            repo=valid(a.owner)+"/"+cfg["service"]
            run("gh","workflow","run","des.yml","--repo",repo,"--ref","develop")
            print("Entrega solicitada:", "https://github.com/"+repo+"/actions")
        elif a.cmd=="publish":
            publish_project(d,a.owner,a.deploy)
        else: check(d,a.cmd=="serve")

if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
