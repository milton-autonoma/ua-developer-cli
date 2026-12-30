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
