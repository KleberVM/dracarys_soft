# DRACARYS - Sistema de Inscripcion Automatizada UMSS

Dracarys es un programa de automatizacion desarrollado para ayudar a estudiantes universitarios de la Universidad Mayor de San Simon (UMSS) a inscribirse a sus respectivas materias de forma eficiente y automatizada.

## Descripcion

Este sistema permite a los estudiantes de la UMSS automatizar el proceso de inscripcion a materias, reduciendo el tiempo de espera y aumentando las probabilidades de exito en la inscripcion. El programa utiliza tecnologias de reconocimiento optico de caracteres (OCR) para resolver captchas y automatiza todo el flujo de inscripcion en el sistema WebSIS.

## Caracteristicas Principales

- Autenticacion segura con encriptacion de datos usando la clave "EcoStylo"
- Almacenamiento local encriptado de credenciales y codigos de inscripcion
- Validacion de seguridad: elimina datos automaticamente si el SIS no coincide
- Carga automatica de datos al iniciar sesion
- Interfaz grafica intuitiva desarrollada con CustomTkinter
- Reconocimiento automatico de captchas mediante OCR
- Reintento automatico hasta lograr el acceso exitoso
- Soporte para inscripcion y cambio de grupos de materias
- Modo manual y automatico de inscripcion
- Sistema de logging para seguimiento de operaciones
- El navegador permanece abierto despues de la inscripcion para verificacion manual
- Proteccion contra multiples instancias simultaneas

## Requisitos del Sistema

### Software Requerido

- Python 3.8 o superior
- Google Chrome (ultima version)
- Sistema Operativo: Windows, Linux o macOS
- Conexion a Internet estable

### Dependencias de Python

```
customtkinter
selenium
webdriver-manager
requests
python-dotenv
tendo
cryptography
```

## Instalacion

### 1. Clonar o Descargar el Repositorio

```bash
git clone https://github.com/tu-usuario/dracarys.git
cd dracarys
```

### 2. Crear un Entorno Virtual

#### En Linux/macOS:
```bash
python3 -m venv .venv
source .venv/bin/activate
```

#### En Windows:
```bash
python -m venv .venv
.venv\Scripts\activate
```

### 3. Instalar Dependencias

```bash
pip install customtkinter
pip install selenium
pip install webdriver-manager
pip install requests
pip install python-dotenv
pip install tendo
pip install cryptography
```

O usando un archivo requirements.txt (si existe):
```bash
pip install -r requirements.txt
```

### 4. Configurar Variables de Entorno

Crear un archivo `.env` en la raiz del proyecto con las siguientes variables:

```
URL_LOGIN=https://tu-api-backend.com/login
URL_INCREMENTAR=https://tu-api-backend.com/incrementar
API_KEY=tu_clave_api_aqui
```

Nota: Estas URLs son opcionales para el funcionamiento basico del sistema.

## Configuracion

### Archivo de Datos Encriptados

El sistema guarda automaticamente los datos del usuario en un archivo llamado `datos_estudiante.json` que esta encriptado con la clave maestra "EcoStylo". Este archivo incluye:

- Codigo SIS
- Contraseña del WebSIS
- Fecha de nacimiento
- Codigos de inscripcion

IMPORTANTE: El sistema valida el codigo SIS cada vez que se inicia sesion. Si el SIS actual no coincide con el SIS guardado en el archivo, el archivo se elimina automaticamente por seguridad. Esto previene que un usuario acceda a los datos de otro usuario.

### Logs del Sistema

El sistema genera logs en el archivo `motor_inscripcion.log` para seguimiento de todas las operaciones realizadas.

## Uso

### 1. Iniciar la Aplicacion

```bash
python inscripcion.py
```

### 2. Inicio de Sesion

- Ingresa tu codigo SIS
- El sistema verificara tu acceso mediante la API backend
- Si es exitoso, se cargara el dashboard principal

### 3. Configurar Datos del Estudiante

En el dashboard principal:

1. **Datos del Estudiante** (Columna 1):
   - Codigo SIS (bloqueado, ya ingresado)
   - Contraseña del WebSIS
   - Fecha de nacimiento (Dia/Mes/Año)
   - Facultad asignada

2. **Codigos de Inscripcion** (Columna 2):
   - Ingresa hasta 5 codigos de inscripcion
   - Estos codigos se usan cuando el sistema lo solicite

3. **Controles Tecnicos** (Columna 3):
   - Boton "Probar Chrome": Inicia el proceso de automatizacion
   - Boton "Guardar Datos": Guarda los datos ingresados de forma encriptada
   - Switch "Modo Manual": Activa/desactiva el modo manual de inscripcion
   - Log de operaciones: Muestra el estado del sistema en tiempo real

IMPORTANTE: Los datos se cargan automaticamente al iniciar sesion. Si el codigo SIS no coincide con los datos guardados, el archivo se elimina por seguridad.

### 4. Inscripcion de Materias

1. Configura el modo de inscripcion (Inscribir o Cambiar)
2. Selecciona las materias deseadas
3. Ingresa los grupos (teorico y practico)
4. Ejecuta el proceso con el boton correspondiente

### 5. Proceso Automatizado

- El sistema abrira Google Chrome automaticamente
- Intentara acceder al WebSIS hasta lograrlo
- Usara OCR para resolver captchas automaticamente
- Si el captcha falla, reintentara indefinidamente hasta lograr acceso
- Una vez dentro, el navegador permanecera abierto para que puedas verificar o continuar manualmente

## Estructura del Proyecto

```
dracarys_soft/
│
├── inscripcion.py              # Archivo principal con la interfaz grafica
├── motor_inscripcion.py        # Motor de automatizacion con Selenium
├── datos_estudiante.json       # Archivo encriptado con datos del usuario
├── motor_inscripcion.log       # Archivo de logs del sistema
├── .env                        # Variables de entorno
└── README.md                   # Este archivo
```

## Seguridad

### Encriptacion de Datos

Todos los datos sensibles (contraseña, fecha de nacimiento, codigos) se almacenan encriptados usando:

- Algoritmo: Fernet (criptografia simetrica)
- Clave maestra: "EcoStylo"
- Hash: SHA-256 para derivacion de clave
- Encoding: Base64 URL-safe

### Validacion de Seguridad por SIS

El sistema implementa una validacion automatica de seguridad:

1. Al iniciar sesion, se carga automaticamente el archivo de datos guardados (si existe)
2. El sistema verifica que el codigo SIS del usuario actual coincida con el SIS guardado
3. Si los codigos NO coinciden, el archivo se elimina automaticamente por seguridad
4. Esto previene que un usuario acceda a los datos de otro usuario

### Recomendaciones

- No compartas tu archivo `datos_estudiante.json` con nadie
- No subas el archivo `.env` a repositorios publicos
- Mantén actualizado tu navegador Chrome
- Usa contraseñas seguras para tu cuenta WebSIS
- Si cambias de usuario, el sistema borrara los datos anteriores automaticamente

## Caracteristicas Tecnicas

### Reintento Inteligente

El sistema implementa un mecanismo de reintento que:
- No tiene limite de intentos
- Detecta errores de captcha automaticamente
- Recarga la pagina y vuelve a intentar
- Solo se detiene cuando llega exitosamente a `stud_main.asp`

### Persistencia del Navegador

- El navegador NO se cierra automaticamente al finalizar
- Esto permite verificar manualmente las inscripciones
- El usuario tiene control total despues del proceso automatizado

### Modo Incognito

- Chrome se abre en modo incognito por defecto
- No se guardan cookies ni historial de navegacion
- Mayor privacidad en el proceso

## Solucion de Problemas

### El navegador no se abre

- Verifica que Chrome este instalado
- Actualiza Chrome a la ultima version
- Verifica tu conexion a Internet

### El OCR no reconoce los captchas

- Verifica tu conexion a Internet
- El sistema reintentara automaticamente
- Si persiste, revisa los logs en `motor_inscripcion.log`

### No puedo guardar datos

- Verifica permisos de escritura en la carpeta
- Asegurate de que la libreria `cryptography` este instalada

### Los datos se borraron automaticamente

- Esto ocurre cuando inicias sesion con un SIS diferente al guardado
- Es una medida de seguridad para proteger la privacidad
- Ingresa tus datos nuevamente y usa el boton "Guardar Datos"

### Error de instancia multiple

- Solo se permite una instancia del programa a la vez
- Cierra cualquier otra ventana de Dracarys abierta

## Notas Importantes

- Este software es para uso educativo y personal
- Respeta los terminos de servicio de la UMSS
- No abuses del sistema automatizado
- Verifica siempre tus inscripciones manualmente
- El autor no se hace responsable del mal uso del software

## Contribuciones

Las contribuciones son bienvenidas. Para contribuir:

1. Haz un fork del proyecto
2. Crea una rama para tu feature (`git checkout -b feature/NuevaCaracteristica`)
3. Commit tus cambios (`git commit -m 'Agregar nueva caracteristica'`)
4. Push a la rama (`git push origin feature/NuevaCaracteristica`)
5. Abre un Pull Request

## Soporte

Para reportar bugs o solicitar nuevas caracteristicas, abre un issue en el repositorio del proyecto.

## Licencia

Este proyecto es de codigo abierto y esta disponible bajo la licencia MIT.

## Creditos

Desarrollado por estudiantes de la UMSS para la comunidad estudiantil.

---

**Version:** 1.0.0  
**Ultima actualizacion:** 2024
