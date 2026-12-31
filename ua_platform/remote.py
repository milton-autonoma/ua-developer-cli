"""Python standard-library client for the central factory. No local Git or cloud tooling."""
import getpass
import contextlib
import io
import json
import os
import tempfile
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from . import cli

FACTORY = cli.FACTORY_REPO
CREATE_WORKFLOW = "factory-create-des.yml"
RETIRE_WORKFLOW = "factory-retire-des.yml"


def _json_request(url, method="GET", headers=None, data=None):
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
        return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        # Never print response bodies, tokens or authorization headers.
        raise SystemExit(f"GitHub API respondió HTTP {exc.code}. Revise acceso, permisos y configuración.") from None
    except (urllib.error.URLError, TimeoutError):
        raise SystemExit("No se pudo conectar a GitHub. Revise la red y reintente.") from None


def _oauth_post(path, data):
    return _json_request("https://github.com"+path,"POST",
                         {"Accept":"application/json","Content-Type":"application/x-www-form-urlencoded"},
                         urllib.parse.urlencode(data).encode())


def device_token(client_id):
    result = _oauth_post("/login/device/code",{"client_id":client_id})
    if "device_code" not in result or result.get("verification_uri") != "https://github.com/login/device":
        raise SystemExit("GitHub App no habilitada para autenticación de dispositivo.")
    print("Autentíquese en https://github.com/login/device con el código: "+result["user_code"],flush=True)
    webbrowser.open("https://github.com/login/device")
    interval=max(5,int(result.get("interval",5)))
    deadline=time.monotonic()+int(result["expires_in"])
    while time.monotonic()<deadline:
        time.sleep(interval)
        token=_oauth_post("/login/oauth/access_token",{
            "client_id":client_id,"device_code":result["device_code"],
            "grant_type":"urn:ietf:params:oauth:grant-type:device_code"})
        if token.get("access_token"): return token["access_token"]
        if token.get("error")=="slow_down": interval+=5
        elif token.get("error")!="authorization_pending":
            raise SystemExit("Autorización GitHub no completada.")
    raise SystemExit("Autorización de dispositivo expirada.")


def token():
    value=os.getenv("UA_GITHUB_TOKEN")
    if not value:
        client_id=os.getenv("UA_GITHUB_CLIENT_ID")
        value=device_token(client_id) if client_id else getpass.getpass("Token GitHub personal autorizado (no se guardará): ")
    if not value or any(c.isspace() for c in value):
        raise SystemExit("Se requiere autorización GitHub.")
    return value


class GitHub:
    def __init__(self, auth=None):
        self._token=auth or token()

    def api(self,path,method="GET",body=None):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("Ruta GitHub inválida.")
        headers={"Authorization":"Bearer "+self._token,"Accept":"application/vnd.github+json",
                 "X-GitHub-Api-Version":"2022-11-28","User-Agent":"ua-platform-cli"}
        data=None
        if body is not None:
            headers["Content-Type"]="application/json"
            data=json.dumps(body).encode()
        return _json_request("https://api.github.com"+path,method,headers,data)

    def ready(self,workflow,variable):
        base="/repos/"+FACTORY
        info=self.api(base)
        if info.get("private") is not True:
            raise SystemExit("Factory central no disponible: el repositorio debe ser privado.")
        value=self.api(base+"/actions/variables/"+variable)
        if value.get("value")!="true":
            raise SystemExit("Factory aún no habilitada. No se enviará ninguna solicitud.")
        default=urllib.parse.quote(info["default_branch"],safe="")
        self.api(base+"/contents/.github/workflows/"+workflow+"?ref="+default)
        if self.api(base+"/actions/workflows/"+workflow).get("state")!="active":
            raise SystemExit("Workflow Factory inactivo.")

    def request(self, workflow, inputs, prefix, wait=True):
        request_id=uuid.uuid4().hex
        inputs={**inputs,"request_id":request_id}
        base="/repos/"+FACTORY+"/actions/workflows/"+workflow
        self.api(base+"/dispatches","POST",{"ref":"develop","inputs":inputs})
        print("Solicitud Factory:",request_id,flush=True)
        if not wait:
            print("Consulte https://github.com/"+FACTORY+"/actions",flush=True)
            return
        for _ in range(30):
            rows=self.api(base+"/runs?event=workflow_dispatch&branch=develop&per_page=50").get("workflow_runs",[])
            found=[r for r in rows if r.get("display_title")==prefix+request_id]
            if len(found)==1:
                print("Pipeline:",found[0]["html_url"],flush=True)
                return
            time.sleep(2)
        print("Solicitud enviada. Consulte Actions por el ID indicado antes de reintentar.")


def doctor():
    client=GitHub()
    user=client.api("/user")
    print("Python: OK | GitHub API: OK ("+user["login"]+")")
    print("No requiere Git, gh, AWS CLI ni Terraform locales.")
    client.ready(CREATE_WORKFLOW,"FACTORY_CREATE_DES_READY")
    client.ready(RETIRE_WORKFLOW,"FACTORY_RETIRE_DES_READY")
    print("Factory de creación y retiro disponible.")


def preflight_create():
    client=GitHub()
    client.ready(CREATE_WORKFLOW,"FACTORY_CREATE_DES_READY")
    return client


def publish(root, owner, deploy=False, client=None):
    """Only publish pristine certified scaffolds; never silently discard local code."""
    if owner!="milton-autonoma":
        raise SystemExit("La Factory solo admite el espacio institucional configurado.")
    cfg=json.loads((root/"ua-service.yaml").read_text(encoding="utf8"))
    if cfg.get("environment")!="des" or cfg.get("domain") not in cli.CONTEXTS or cfg.get("source") not in ("synthetic","rest"):
        raise SystemExit("Contrato de servicio inválido.")
    if deploy and cfg["source"]!="synthetic":
        raise SystemExit("Entrega automática limitada a servicios sintéticos.")
    if len(cfg.get("routes",[]))!=1:
        raise SystemExit("El autoservicio inicial exige un arquetipo certificado de una operación; no sobrescribirá código modificado.")
    operation=cli.valid(cfg["routes"][0].rsplit("/",1)[-1])
    with tempfile.TemporaryDirectory(prefix="ua-verify-") as temp:
        with contextlib.redirect_stdout(io.StringIO()):
            pristine=cli.create(Path(temp),cfg["domain"],cfg["name"],operation,cfg["source"])
        for path in pristine.rglob("*"):
            if not path.is_file(): continue
            relative=path.relative_to(pristine)
            target=root/relative
            if not target.is_file() or target.read_bytes()!=path.read_bytes():
                raise SystemExit("El código local difiere del arquetipo certificado: "+str(relative)+". No se publicará sin revisión.")
        # Never silently omit user files. Local tooling and state caches are not source.
        expected={p.relative_to(pristine) for p in pristine.rglob("*") if p.is_file()}
        for directory, folders, files in os.walk(root):
            folders[:]=[d for d in folders if d not in (".venv",".git","__pycache__",".terraform",".pytest_cache")]
            for filename in files:
                relative=(Path(directory)/filename).relative_to(root)
                if relative in expected or filename==".terraform.lock.hcl" or filename.endswith(".plan") or ".tfstate" in filename or filename.startswith(".env"):
                    continue
                raise SystemExit("Archivo local no certificado: "+str(relative)+". No se publicará automáticamente.")
    client=client or preflight_create()
    cli.check(root)
    client.request(CREATE_WORKFLOW,{"context":cfg["domain"],"name":cfg["name"],
                    "operation":operation,"source":cfg["source"],"deploy":str(deploy).lower(),
                    "client_version":"0.3.4"},"UA Factory Create DES ")
    print("Repositorio solicitado: https://github.com/"+owner+"/"+cfg["service"])


def retire(cfg,apply,delete_repo):
    client=GitHub()
    client.ready(RETIRE_WORKFLOW,"FACTORY_RETIRE_DES_READY")
    client.request(RETIRE_WORKFLOW,{"context":cfg["domain"],"name":cfg["name"],
                    "apply":str(apply).lower(),"delete_repo":str(delete_repo).lower()},
                    "UA Factory Retire DES ")


def deploy(cfg,owner):
    if owner!="milton-autonoma" or cfg.get("source")!="synthetic":
        raise SystemExit("Entrega automática limitada a servicios sintéticos institucionales.")
    from .lifecycle import service_identity
    service,_=service_identity(cfg)
    client=GitHub()
    client.api("/repos/"+owner+"/"+service+"/actions/workflows/des.yml/dispatches","POST",{"ref":"develop"})
    print("Entrega solicitada: https://github.com/"+owner+"/"+service+"/actions")
