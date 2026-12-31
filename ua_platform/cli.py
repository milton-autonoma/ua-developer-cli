"""UA Developer Platform - CLI piloto DES."""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, webbrowser, threading, time, uuid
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

def ensure_tools(delivery):
    for tool in (["git","gh","aws","terraform"] if delivery else ["git","gh"]):
        if not shutil.which(tool):
            raise SystemExit(f"Instale {tool} para continuar.")

def aws_preflight(profile=None):
    ensure_tools(True)
    # Explicit profile ignores expired credentials inherited from the terminal.
    source_env=os.environ.copy()
    if profile:
        for key in ("AWS_ACCESS_KEY_ID","AWS_SECRET_ACCESS_KEY","AWS_SESSION_TOKEN","AWS_SECURITY_TOKEN","AWS_CREDENTIAL_EXPIRATION","AWS_DEFAULT_PROFILE"):
            source_env.pop(key,None)
        source_env["AWS_PROFILE"]=profile
    command=["aws"]+(["--profile",profile] if profile else [])
    def aws_json(*args,env=source_env):
        result=subprocess.run([*command,*args],env=env,capture_output=True,text=True)
        if result.returncode:
            if "ExpiredToken" in result.stderr or "ExpiredTokenException" in result.stderr:
                raise SystemExit("Credenciales AWS expiradas. Renueve la sesión o use --profile default. No se crearán recursos nuevos.")
            raise SystemExit("AWS no pudo autenticar la sesión o exportar sus credenciales. Verifique aws sts get-caller-identity y el perfil elegido.")
        try: return json.loads(result.stdout)
        except (ValueError,TypeError): raise SystemExit("Respuesta AWS inválida durante preflight.")
    identity=aws_json("sts","get-caller-identity")
    if identity.get("Account")!="312978400530":
        raise SystemExit("La cuenta AWS no corresponde a DES UA.")
    creds=aws_json("configure","export-credentials","--format","process")
    if not creds.get("AccessKeyId") or not creds.get("SecretAccessKey"):
        raise SystemExit("AWS no devolvió credenciales utilizables.")
    # Only Terraform child processes receive the exported credentials.
    env=source_env.copy()
    env.update(AWS_ACCESS_KEY_ID=creds["AccessKeyId"],AWS_SECRET_ACCESS_KEY=creds["SecretAccessKey"],AWS_REGION="us-east-1",AWS_DEFAULT_REGION="us-east-1")
    for key in ("AWS_PROFILE","AWS_DEFAULT_PROFILE","AWS_SECURITY_TOKEN","AWS_CREDENTIAL_EXPIRATION"):
        env.pop(key,None)
    if creds.get("SessionToken"): env["AWS_SESSION_TOKEN"]=creds["SessionToken"]
    else: env.pop("AWS_SESSION_TOKEN",None)
    print("AWS DES: autenticación validada.")
    return env

FACTORY_REPO="milton-autonoma/ua-developer-cli"
FACTORY_WORKFLOW="factory-des.yml"

def factory_ready(workflow=FACTORY_WORKFLOW, variable="FACTORY_DES_READY"):
    ensure_tools(False)
    try:
        info=json.loads(capture("gh","api","repos/"+FACTORY_REPO))
        if info.get("private") is not True:
            raise SystemExit("La Factory central debe estar en un repositorio privado. Solicite su activación al administrador.")
        ready=capture("gh","variable","get",variable,"--repo",FACTORY_REPO,"--json","value","--jq",".value")
        if ready!="true": raise ValueError()
        capture("gh","api",f"repos/{FACTORY_REPO}/contents/.github/workflows/{workflow}?ref={info['default_branch']}")
        capture("gh","workflow","view",workflow,"--repo",FACTORY_REPO)
    except (subprocess.CalledProcessError,ValueError,KeyError):
        raise SystemExit("Factory DES aún no está habilitada. No se crearán ni eliminarán recursos. Solicite su activación al administrador.")
    print("Factory DES disponible: "+workflow+" (sin credenciales AWS locales).")

def factory_preflight():
    factory_ready()

def doctor():
    ensure_tools(False)
    run("gh","auth","status")
    print("Python, Git y GitHub CLI: OK. AWS CLI y Terraform no son necesarios en modo remoto.",flush=True)
    factory_ready()
    factory_ready("factory-retire-des.yml","FACTORY_RETIRE_DES_READY")

def set_delivery_variables(repo, role, execution):
    values={"DES_ROLE":role,"EXECUTION_ROLE":execution,
            "SUBNETS_JSON":json.dumps(["subnet-07a1505506dd4134c","subnet-0806ac943efe894d5"]),
            "SECURITY_GROUP":"sg-09caa3ebd290caf3e","STATE_BUCKET":"ua-api-iac-tfstate-312978400530-us-east-1"}
    for key,value in values.items():
        subprocess.run(["gh","variable","set",key,"--repo",repo],input=value,text=True,check=True)
    subprocess.run(["gh","variable","set","CD_DES_ENABLED","--repo",repo,"--body","true"],check=True)

def configure_factory(cfg,repo):
    request_id=uuid.uuid4().hex
    run("gh","workflow","run",FACTORY_WORKFLOW,"--repo",FACTORY_REPO,"--ref","develop",
        "-f",f"context={cfg['domain']}","-f",f"name={cfg['name']}","-f",f"request_id={request_id}")
    print("Solicitud Factory:",request_id,flush=True)
    run_id=None
    for _ in range(30):
        rows=json.loads(capture("gh","run","list","--repo",FACTORY_REPO,"--workflow",FACTORY_WORKFLOW,"--branch","develop","--event","workflow_dispatch","--limit","50","--json","displayTitle,databaseId"))
        found=[row["databaseId"] for row in rows if row["displayTitle"]=="UA Factory DES "+request_id]
        if len(found)==1:
            run_id=str(found[0]); break
        time.sleep(3)
    if not run_id: raise SystemExit("Solicitud enviada. Identificador: "+request_id+". Revise Actions antes de reintentar.")
    print("Factory pipeline:",f"https://github.com/{FACTORY_REPO}/actions/runs/{run_id}",flush=True)
    run("gh","run","watch",run_id,"--repo",FACTORY_REPO,"--exit-status")
    jobs=json.loads(capture("gh","run","view",run_id,"--repo",FACTORY_REPO,"--json","jobs"))["jobs"]
    if not any(j["name"]=="provision" and j["conclusion"]=="success" for j in jobs):
        raise SystemExit("Factory no aprovisionó los roles. CD sigue deshabilitado.")
    prefix="ua-des-"+cfg["service"].removeprefix("ua-")
    arn="arn:aws:iam::312978400530:role/ua/factory/des/"+prefix
    set_delivery_variables(repo,arn+"-github-delivery",arn+"-execution")

def immutable_oidc_subject(repo, metadata):
    """Bind trust to the actual private GitHub repository, not just its name."""
    owner, name = repo.split("/")
    if (metadata.get("full_name") != repo or metadata.get("private") is not True
            or metadata.get("owner", {}).get("login") != owner or metadata.get("archived") is True):
        raise SystemExit("Metadatos del repositorio no coinciden.")
    ids = (metadata["owner"].get("id"), metadata.get("id"))
    if any(type(i) is not int or i <= 0 for i in ids):
        raise SystemExit("GitHub no devolvió identificadores válidos.")
    return f"repo:{owner}@{ids[0]}/{name}@{ids[1]}:environment:DES"

def configure_delivery(root, cfg, repo, env):
    metadata=json.loads(capture("gh","api","repos/"+repo))
    env={**env,"TF_VAR_oidc_subject":immutable_oidc_subject(repo,metadata)}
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
    set_delivery_variables(repo,output("output","-raw","des_role"),output("output","-raw","execution_role"))

def publish_project(root, owner, delivery=False, profile=None, aws_env=None, local_bootstrap=False, factory_checked=False):
    root=root.resolve()
    cfg=json.loads((root/"ua-service.yaml").read_text())
    repo=valid(owner)+"/"+cfg["service"]
    if delivery and (owner!="milton-autonoma" or cfg.get("source")!="synthetic" or not (root/"bootstrap/main.tf").is_file()):
        raise SystemExit("Entrega automática limitada a proyectos sintéticos nuevos de milton-autonoma.")
    local_bootstrap=local_bootstrap or profile is not None
    ensure_tools(delivery and local_bootstrap)
    if delivery:
        if local_bootstrap and aws_env is None: aws_env=aws_preflight(profile)
        if not local_bootstrap and not factory_checked: factory_preflight()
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
        if local_bootstrap: configure_delivery(root,cfg,repo,aws_env)
        else: configure_factory(cfg,repo)
    run("git","push","-u","origin","develop")
    print("Pipeline:", "https://github.com/"+repo+"/actions")

def _main():
    p=argparse.ArgumentParser(prog="ua",description=__doc__)
    p.add_argument("--version",action="version",version="ua 0.3.4")
    sub=p.add_subparsers(dest="cmd",required=True)
    for cmd in ["create","add","check","serve","publish","demo","list","contexts","deploy","delete","doctor"]:
        s=sub.add_parser(cmd)
        if cmd=="create":
            s.add_argument("name")
            s.add_argument("--domain","--context",dest="domain")
            s.add_argument("--operation")
            s.add_argument("--source",choices=["synthetic","rest"],default="synthetic")
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--profile",help="Perfil AWS del administrador (activa bootstrap local de compatibilidad)")
            s.add_argument("--local-bootstrap",action="store_true",help="Solo administrador: bootstrap local en vez de Factory")
            s.add_argument("--publish",action="store_true")
            s.add_argument("--deploy",action="store_true",help="Aprovisionar roles y habilitar CD DES; genera costos ECS")
        elif cmd not in ["demo","list","contexts","doctor"]:
            s.add_argument("service",type=Path)
        if cmd=="add": s.add_argument("operation")
        if cmd=="publish":
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--deploy",action="store_true")
            s.add_argument("--profile",help="Perfil AWS del administrador (activa bootstrap local de compatibilidad)")
            s.add_argument("--local-bootstrap",action="store_true",help="Solo administrador: bootstrap local en vez de Factory")
        if cmd=="delete":
            s.add_argument("--profile",help="Solo administrador: retiro local excepcional; por defecto usa la Factory")
            s.add_argument("--apply",action="store_true",help="Ejecutar el retiro del servicio")
            s.add_argument("--confirm",help="Nombre exacto del servicio")
            s.add_argument("--delete-repo",action="store_true",help="Eliminar el repositorio después del retiro; por defecto se archiva")
        if cmd=="deploy":
            s.add_argument("--owner",default="milton-autonoma")
            s.add_argument("--env",choices=["des"],default="des")
    a=p.parse_args()
    if a.cmd=="create":
        if a.deploy and (a.owner!="milton-autonoma" or a.source!="synthetic"):
            p.error("--deploy solo permite servicios sintéticos en milton-autonoma")
        local_bootstrap=a.local_bootstrap or a.profile is not None
        aws_env=aws_preflight(a.profile) if a.deploy and local_bootstrap else None
        if (a.publish or a.deploy) and not local_bootstrap:
            from . import remote
            client=remote.preflight_create()
        d=create(Path.cwd(),a.domain,a.name,a.operation,a.source)
        if a.publish or a.deploy:
            if local_bootstrap:
                publish_project(d,a.owner,a.deploy,a.profile,aws_env,local_bootstrap)
            else:
                remote.publish(d,a.owner,a.deploy,client)
    elif a.cmd=="doctor":
        from . import remote
        remote.doctor()
    elif a.cmd=="delete":
        from .lifecycle import delete_service
        delete_service(a.service.resolve(),a.profile,a.apply,a.confirm,a.delete_repo)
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
            from . import remote
            remote.deploy(cfg,a.owner)
        elif a.cmd=="publish":
            if a.local_bootstrap or a.profile:
                publish_project(d,a.owner,a.deploy,a.profile,local_bootstrap=True)
            else:
                from . import remote
                remote.publish(d,a.owner,a.deploy)
        else: check(d,a.cmd=="serve")

def main():
    try:
        _main()
    except subprocess.CalledProcessError as exc:
        program=Path(str(exc.cmd[0])).name if isinstance(exc.cmd,(list,tuple)) and exc.cmd else "comando"
        raise SystemExit(f"Falló {program} (código {exc.returncode}). Si el repositorio ya fue creado por UA, reanude con ua publish <servicio> --owner milton-autonoma --deploy (o --local-bootstrap --profile <perfil> para administrador).")
    except KeyboardInterrupt:
        raise SystemExit(130)

if __name__=="__main__":
    main()

