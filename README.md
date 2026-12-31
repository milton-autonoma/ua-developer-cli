# UA Developer CLI
**0.3.4 — Estación Python-only.** Instale Python 3.12 y el wheel UA descargado de CI (no clone con Git).
```powershell
py -3.12 -m pip install .\ua_platform_cli-0.3.4-py3-none-any.whl
ua doctor
ua create invoices --context logistics --deploy
```
El único requisito local es Python/pip; Git, gh, AWS CLI, Docker y Terraform quedan en los runners.
La autenticación GitHub usa REST y Device Flow si la institución configura `UA_GITHUB_CLIENT_ID`
(GitHub App con Device Flow habilitado); alternativamente acepte el token de usuario autorizado en el
prompt oculto o una variable de entorno de sesión `UA_GITHUB_TOKEN`. No se almacena el token en disco.
La Factory crea el repo privado bajo su identidad central; el actor autorizado recibe invitación de
colaborador. No se comparte el token central. El cliente envía únicamente el contrato certificado de
una operación, no código local arbitrario: si el proyecto fue modificado, el CLI rechaza la publicación
para no perder cambios. Aún se debe activar Factory una vez; no hay despliegue real certificado.
`ua deploy` requiere acceso GitHub al repo; una invitación pendiente debe ser aceptada.
Las secciones anteriores a 0.3.4 describen el flujo histórico y la alternativa administrativa.
En una carpeta vacía use `ua demo` con demo-001; datos sintéticos exclusivamente.

Para crear un proyecto ejecute en orden
- `ua create students --domain academic`
- `ua add ua-academic-students-api average`
- `ua check ua-academic-students-api`
- `ua serve ua-academic-students-api`

La plantilla DES incluida pertenece a las API generadas. Requiere configurar AWS y validar Terraform antes de desplegar. Este repositorio solo ejecuta CI.

## Perfil REST experimental (0.2.1)
En un directorio vacío ejecute `ua create students --domain academic --source rest` y luego `ua check ua-academic-students-api`. Las pruebas simulan HTTP sin tráfico externo. El perfil por defecto sigue siendo synthetic.

Para servir, defina UA_REST_BASE_URL con una base HTTPS de laboratorio. El adaptador GET añade la misma ruta de la API generada y espera JSON con student_id igual a demo-001, synthetic igual a true y data. Sin configuración devuelve 503. No sigue redirecciones. Solo se admite el identificador de prueba. No use datos institucionales. El despliegue DES todavía no inyecta esta variable.

## Contextos y entrega continua (0.2.2)
- `ua contexts` muestra los dominios institucionales.
- `ua create suppliers --context logistics` selecciona Logística; también se acepta logistica. Sin contexto, una terminal interactiva pregunta cuál utilizar.
- El contexto queda registrado en nombre, rutas, manifiesto y etiquetas de Terraform. Los ejemplos siguen siendo sintéticos.
- `ua deploy ua-logistics-suppliers-api --env des` solicita el workflow del servicio publicado desde develop.
- El workflow ejecuta pruebas, build único, smoke tests, validación Terraform, publicación del artefacto y, cuando se habilita CD, publicación ECR por digest, plan/apply ECS y verificación de revisión.
- Para CD en cada push a develop, configure la variable **de repositorio** CD_DES_ENABLED=true únicamente después de configurar y verificar el entorno DES (DES_ROLE, EXECUTION_ROLE, SUBNETS_JSON, SECURITY_GROUP, STATE_BUCKET). El rol debe confiar en ese repositorio y entorno DES y limitarse a sus recursos. La opción manual también requiere estas variables. No activar para perfil REST ni datos reales.
- El despliegue actual es ECS privado con health check de contenedor, no incluye ALB/API Gateway, ni promoción DEV/PRD. Mantener una tarea activa genera costos. La plantilla nueva usa nombres ua-des-*; no actualizar infraestructura anterior sin plan de migración.

## Aprovisionamiento en una orden (0.2.3)
`ua create invoices --context logistics --publish` genera, prueba, crea el repositorio privado, publica y activa CI.
`ua create invoices --context logistics --deploy` hace lo mismo y, antes del primer push, genera y aplica los roles dedicados con Terraform, configura variables GitHub y habilita CD DES. Requiere git, gh autenticado, AWS CLI v2 con credenciales autorizadas de bootstrap y Terraform >= 1.10. La aplicación de bootstrap solo acepta creaciones de los cuatro recursos IAM definidos o cambios nulos/lecturas. El push ejecuta CI y, si aprueba, CD en la misma ejecución. Crea ECS de una tarea con costo recurrente. Solo datos sintéticos, cuenta UA y DES. El backend estatal y la red privada son los institucionales ya verificados para este MVP. Sin ALB/API Gateway ni DEV/PRD. Ante fallo antes del push, `ua publish ua-logistics-invoices-api --owner milton-autonoma --deploy` reanuda si el repo fue registrado por la CLI; nunca adopta silenciosamente un remoto ajeno. Bootstrap usa credenciales AWS locales solo en el proceso hijo Terraform. Los deploys de aplicación son exclusivamente OIDC. Pendiente de prueba integral en AWS; no habilita repos existentes.

## Preflight y reanudación (0.2.4)
Antes de crear el proyecto o el repositorio con --deploy, el CLI valida herramientas, cuenta AWS y exportación de credenciales. Si una sesión temporal heredada expiró, seleccione explícitamente un perfil válido mediante `--profile default` (o su perfil autorizado). El perfil explícito se ejecuta sin las credenciales temporales heredadas; no modifica su entorno de PowerShell. Si un repositorio fue creado y el bootstrap falló, reanude con `ua publish ua-logistics-invoices-api --owner milton-autonoma --deploy --profile default`. La marca local permite reutilizar el repositorio privado existente. El CLI no vuelve a crear el proyecto ni el repositorio.

## Factory central (0.3.1)
`ua create orders --context logistics --deploy` utiliza Factory DES en GitHub. El equipo solo necesita Python, Git, gh y permisos GitHub; no necesita AWS CLI, Terraform ni perfil AWS. El CLI crea el repositorio privado, solicita a la Factory el bootstrap IAM con un workflow de GitHub y espera a que termine. Solo tras verificar su job provision configura variables y publica develop, activando el CI/CD de aplicación. La Factory debe activarse una vez por un administrador siguiendo factory-bootstrap/README.md. Mientras no esté habilitada, el preflight no crea proyecto ni repositorio. La alternativa transitoria para administradores es `--deploy --local-bootstrap --profile default`; pasar --profile también conserva compatibilidad con la versión anterior. No se han creado roles ni habilitado CD desde esta versión.

### OIDC de repositorios nuevos
El bootstrap usa el subject inmutable de GitHub (IDs del propietario y repositorio, ambiente DES) obtenido de la API después de crear el repositorio privado. No se usan comodines ni credenciales AWS en el equipo del desarrollador en modo Factory. Los roles antiguos se deben corregir mediante un plan IAM revisado, sin recrearlos.


### Retiro de servicios (0.3.3)

El modo normal es remoto y solicita el retiro a la Factory protegida en GitHub Actions. No requiere AWS CLI, Terraform ni perfiles AWS locales.
No se retiran DEV/PRD, fuentes REST/servicios reales ni recursos compartidos.
El servicio debe tener contrato local y remoto, repo privado activo y exclusivamente el workflow DES del arquetipo.

```powershell
ua doctor
ua delete ua-logistics-invoices-api
ua delete ua-logistics-invoices-api --apply --confirm ua-logistics-invoices-api
```

La primera ejecución solo muestra y valida los planes de retiro. La segunda vuelve a planificar,
deshabilita CD antes de destruir y bloquea si hay ejecuciones pendientes. Detiene el servicio ECS,
retira las revisiones activas de su familia de tasks, vacía exclusivamente su ECR, destruye los
recursos y roles de sus dos states Terraform y comprueba el inventario AWS.
Conserva los states S3, el clúster, la VPC, las subredes, el security group, el proveedor OIDC,
la Factory y sus permisos. Por defecto archiva el repo para preservar historial y auditoría.
Solo con `--delete-repo` adicional lo elimina permanentemente (requiere permisos GitHub de borrado).
Conserva las revisiones inactivas de ECS según el ciclo de vida de AWS; no son workloads ejecutándose.

Si hay recursos sin state, contratos remotos ausentes, otro pipeline, errores de permisos
o ejecuciones pendientes, el retiro se detiene: no debe eliminarse por prefijo ni forzar el state.
Si se interrumpe después de desactivar CD, no se reactiva automáticamente. No ejecutar
publish/deploy ni solicitudes Factory concurrentes durante el retiro. La modalidad excepcional del administrador local sigue disponible con --profile default.
La Factory de retiro debe habilitarse una sola vez; no se activa al instalar el CLI.


### Estación del desarrollador sin nube

Instalar únicamente Python 3.12, el wheel y autenticar con la identidad GitHub institucional.
Ejecutar `ua doctor`. No instalar Git, GitHub CLI, AWS CLI ni Terraform. La Factory central
debe ser privada, estar protegida y tener habilitados los workflows en la rama por defecto;
`ua doctor` comprueba disponibilidad antes de crear o retirar. Un administrador habilita los
roles y los entornos de Factory una sola vez. El runner usa OIDC, no access keys persistentes.
