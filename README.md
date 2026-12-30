# UA Developer CLI
Python 3.10+. Desde el repositorio ejecute `python -m pip install .`. En una carpeta vacía use `ua demo` con el identificador demo-001. Datos sintéticos exclusivamente.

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
