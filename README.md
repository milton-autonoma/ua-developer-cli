# UA Developer CLI
Python 3.10+. Desde el repositorio ejecute `python -m pip install .`. En una carpeta vacía use `ua demo` con el identificador demo-001. Datos sintéticos exclusivamente.

Para crear un proyecto ejecute en orden
- `ua create students --domain academic`
- `ua add ua-academic-students-api average`
- `ua check ua-academic-students-api`
- `ua serve ua-academic-students-api`

La plantilla DES incluida pertenece a las API generadas. Requiere configurar AWS y validar Terraform antes de desplegar. Este repositorio solo ejecuta CI.
