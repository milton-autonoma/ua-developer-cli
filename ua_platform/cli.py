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
    root=folder/service
    if root.exists():
        raise SystemExit("Servicio existente. Use add o check.")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        d=Path(tmp)/service
        (d/".github/workflows").mkdir(parents=True)
        (d/"infra").mkdir()
        for f in ["main.py","check.py","requirements.txt","Dockerfile","infra/main.tf",".github/workflows/des.yml"]:
            (d/f).write_text((T/("rest_check.py" if source=="rest" and f=="check.py" else Path(f).name)).read_text(encoding="utf8").replace("RESOURCE_NAME","ua-des-"+service.removeprefix("ua-")).replace("SERVICE",service).replace("CONTEXT",domain).replace("student_id",param),encoding="utf8")
        (d/".gitignore").write_text(".venv/\n__pycache__/\n.env*\n.terraform/\n*.tfstate*\n*.tfvars\n")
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

def main():
    p=argparse.ArgumentParser(prog="ua",description=__doc__)
    p.add_argument("--version",action="version",version="ua 0.2.2")
    sub=p.add_subparsers(dest="cmd",required=True)
    for cmd in ["create","add","check","serve","publish","demo","list","contexts","deploy"]:
        s=sub.add_parser(cmd)
        if cmd=="create":
            s.add_argument("name")
            s.add_argument("--domain","--context",dest="domain")
            s.add_argument("--operation")
            s.add_argument("--source",choices=["synthetic","rest"],default="synthetic")
        elif cmd not in ["demo","list","contexts"]:
            s.add_argument("service",type=Path)
        if cmd=="add": s.add_argument("operation")
        if cmd=="publish": s.add_argument("--owner",required=True)
        if cmd=="deploy":
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--env",choices=["des"],default="des")
    a=p.parse_args()
    if a.cmd=="create":
        create(Path.cwd(),a.domain,a.name,a.operation,a.source)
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
            check(d)
            if (d/".git").exists(): raise SystemExit("Ya existe Git. Revise el remoto.")
            run("gh","auth","status")
            run("git","init","-b","develop")
            run("git","add","--","main.py","op_*.py","requirements.txt","check.py","Dockerfile",".gitignore",".dockerignore","ua-service.yaml","infra/main.tf",".github/workflows/des.yml")
            run("git","commit","-m","feat: piloto UA DES")
            run("gh","repo","create",valid(a.owner)+"/"+cfg["service"],"--private","--source=.","--remote=origin","--push")
        else: check(d,a.cmd=="serve")

if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: pass
