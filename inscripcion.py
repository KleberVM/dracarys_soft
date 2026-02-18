import base64
import hashlib
import json
import os
import sys
import threading  # Necesario para que la ventana no se congele
import time
from tkinter import messagebox

import customtkinter as ctk
import requests
from cryptography.fernet import Fernet
from dotenv import load_dotenv
from tendo import singleton

import motor_inscripcion

try:
    me = singleton.SingleInstance()
except singleton.SingleInstanceException:
    messagebox.showwarning(
        "Dracarys - Instancia Activa",
        "El sistema de inscripcion ya estA abierto.\n"
        "Solo se permite una sesion a la vez.",
    )
    sys.exit()

# Configuracion de Conexion
URL_LOGIN = os.getenv("URL_LOGIN")
URL_TOKEN = os.getenv("URL_TOKEN")
URL_INCREMENTAR = os.getenv("URL_INCREMENTAR")
URL_FACULTADES = os.getenv("URL_FACULTADES")
API_KEY = os.getenv("API_KEY")

# Configuracion de Encriptacion
LLAVE_MAESTRA = os.getenv("LLAVE")
ARCHIVO_DATOS = "datos_estudiante.json"


# Generar clave Fernet desde la llave maestra
def generar_clave_fernet(llave_maestra):
    """Genera una clave Fernet válida desde una frase"""
    hash_obj = hashlib.sha256(llave_maestra.encode())
    clave_base64 = base64.urlsafe_b64encode(hash_obj.digest())
    return clave_base64


CLAVE_ENCRIPTACION = generar_clave_fernet(LLAVE_MAESTRA)
cipher = Fernet(CLAVE_ENCRIPTACION)

# Configuracion de apariencia
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class AppInscripcion(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Dracarys")
        self.geometry("1100x750")

        # Contenedor principal para cambiar entre Login y Dashboard
        self.container = ctk.CTkFrame(self, fg_color="transparent")
        self.container.pack(fill="both", expand=True)

        # Iniciar en la pantalla de Login
        self.show_login()

    # ============================================================
    # PANTALLA DE LOGIN
    # ============================================================
    def show_login(self):
        # Limpiar contenedor
        for widget in self.container.winfo_children():
            widget.destroy()

        self.frame_login = ctk.CTkFrame(self.container, width=400, height=450)
        self.frame_login.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            self.frame_login,
            text="DRACARYS",
            font=("Roboto", 28, "bold"),
            text_color="#3B8ED0",
        ).pack(pady=(30, 10))
        ctk.CTkLabel(
            self.frame_login,
            text="Ingresa tu Codigo SIS para continuar",
            font=("Roboto", 13),
        ).pack(pady=(0, 20))

        self.entry_login_sis = ctk.CTkEntry(
            self.frame_login, placeholder_text="Codigo SIS", width=250, height=40
        )
        self.entry_login_sis.pack(pady=10)

        # Vinculamos la tecla Enter para loguear rApido
        self.entry_login_sis.bind("<Return>", lambda e: self.verificar_acceso())

        self.btn_ingresar = ctk.CTkButton(
            self.frame_login,
            text="Verificar Acceso",
            command=self.verificar_acceso,
            width=250,
            height=40,
        )
        self.btn_ingresar.pack(pady=20)

        self.lbl_status = ctk.CTkLabel(self.frame_login, text="", text_color="red")
        self.lbl_status.pack()

    def verificar_acceso(self):
        """Prepara la interfaz y lanza la peticion en un hilo separado"""
        sis = self.entry_login_sis.get()
        if not sis:
            self.lbl_status.configure(text="Debes ingresar tu codigo SIS")
            return

        # Bloquear boton para evitar multiples clics
        self.btn_ingresar.configure(state="disabled", text="Conectando...")
        self.lbl_status.configure(
            text="Despertando servidor en Render...", text_color="cyan"
        )

        # Iniciar variables de control para el contador
        self.peticion_activa = True
        self.tiempo_restante = 45  # Render suele tardar esto en despertar
        self.actualizar_contador()

        # Lanzar la peticion real en un hilo secundario
        headers = {"X-API-KEY": API_KEY, "Content-Type": "application/json"}
        payload = {"sis": sis}

        hilo_api = threading.Thread(
            target=self.ejecutar_peticion_backend, args=(sis, headers, payload)
        )
        hilo_api.daemon = True  # Se cierra si se cierra la app
        hilo_api.start()

    def actualizar_contador(self):
        """Actualiza el texto del estado cada segundo"""
        if self.peticion_activa and self.tiempo_restante > 0:
            self.lbl_status.configure(
                text=f"Esperando respuesta... {self.tiempo_restante}s"
            )
            self.tiempo_restante -= 1
            # Llamada recursiva cada 1000ms (1 segundo) usando el loop de Tkinter
            self.after(1000, self.actualizar_contador)
        elif self.tiempo_restante <= 0:
            self.lbl_status.configure(
                text="El servidor esta tardando mas de lo comun..."
            )

    def ejecutar_peticion_backend(self, sis, headers, payload):
        """Esta funcion corre en el hilo secundario para no congelar la UI"""
        try:
            # Peticion con timeout largo para darle tiempo a Render a despertar
            response = requests.post(
                URL_LOGIN, headers=headers, json=payload, timeout=50
            )
            data = response.json()

            # Volver al hilo principal para actualizar la UI
            self.after(0, lambda: self.procesar_respuesta_api(data, sis, headers))

        except Exception as e:
            self.after(
                0,
                lambda: self.finalizar_con_error(
                    f"Error de conexion con el servidor vuelva a ingresar"
                ),
            )

    def procesar_respuesta_api(self, data, sis, headers):
        """Maneja el resultado final de la API en el hilo principal"""
        self.peticion_activa = False
        self.btn_ingresar.configure(state="normal", text="Verificar Acceso")

        if data.get("success") and data.get("exists"):
            user_data = data.get("usuario")
            if not user_data.get("enabled"):
                self.lbl_status.configure(
                    text="Usuario deshabilitado en sistema", text_color="orange"
                )
                return

            self.sis = user_data.get("sis")
            self.nromaterias = user_data.get("nromaterias")
            self.facultades = user_data.get("facultades")
            self.headers_api = headers
            self.cache_materias = {}
            self.es_token = False

            self.btn_ingresar.configure(state="disabled", text="Conectando...")
            self.lbl_status.configure(
                text="Sincronizando materias...", text_color="blue"
            )
            self.cargar_datos_iniciales_y_avanzar(sis, headers)
        else:
            self.lbl_status.configure(text="Verificando token...", text_color="cyan")
            hilo_token = threading.Thread(target=self.verificar_token, args=(sis,))
            hilo_token.daemon = True
            hilo_token.start()

    def verificar_token(self, token):
        """Verifica si el codigo ingresado es un token valido"""
        try:
            url_completa = f"{URL_TOKEN}{token}"
            print(f"Verificando token en: {url_completa}")
            headers = {"X-API-KEY": API_KEY, "Content-Type": "application/json"}
            response = requests.get(url_completa, headers=headers, timeout=10)

            print(f"Status code: {response.status_code}")

            if response.status_code != 200:
                print(f"Error: Respuesta no exitosa - {response.status_code}")
                self.after(
                    0,
                    lambda: self.lbl_status.configure(
                        text="Token no encontrado", text_color="red"
                    ),
                )
                self.after(
                    0,
                    lambda: self.btn_ingresar.configure(
                        state="normal", text="Verificar Acceso"
                    ),
                )
                return

            data = response.json()
            print(f"Respuesta del servidor: {data}")
            print(f"enabled: {data.get('enabled')} (tipo: {type(data.get('enabled'))})")
            print(f"usos: {data.get('usos')} (tipo: {type(data.get('usos'))})")

            enabled = data.get("enabled")
            usos = data.get("usos", 0)

            if enabled is True and usos > 0:
                print("Token valido! Procediendo...")
                self.token_usado = token
                self.sis = "0"  # SIS ficticio numerico para evitar errores
                self.nromaterias = 5
                self.headers_api = {"X-API-KEY": API_KEY}
                self.cache_materias = {}
                self.es_token = True

                # Obtener facultades desde la API
                self.facultades = self.obtener_facultades_desde_api()

                self.after(
                    0,
                    lambda u=usos: self.lbl_status.configure(
                        text=f"Token valido. Usos restantes: {u}",
                        text_color="green",
                    ),
                )
                self.after(
                    0,
                    lambda: self.btn_ingresar.configure(
                        state="disabled", text="Conectando..."
                    ),
                )
                self.after(
                    0,
                    lambda t=token: self.cargar_datos_iniciales_y_avanzar(
                        t, self.headers_api
                    ),
                )
            else:
                print(f"Token invalido - enabled: {enabled}, usos: {usos}")
                if usos == 0:
                    mensaje = "Token sin usos disponibles"
                elif not enabled:
                    mensaje = "Token deshabilitado"
                else:
                    mensaje = "Token no valido"

                self.after(
                    0,
                    lambda m=mensaje: self.lbl_status.configure(
                        text=m, text_color="red"
                    ),
                )
                self.after(
                    0,
                    lambda: self.btn_ingresar.configure(
                        state="normal", text="Verificar Acceso"
                    ),
                )
        except Exception as e:
            print(f"Excepcion al verificar token: {e}")
            import traceback

            traceback.print_exc()
            self.after(
                0,
                lambda: self.lbl_status.configure(
                    text=f"Error: {str(e)}", text_color="red"
                ),
            )
            self.after(
                0,
                lambda: self.btn_ingresar.configure(
                    state="normal", text="Verificar Acceso"
                ),
            )

    def cargar_datos_iniciales_y_avanzar(self, sis, headers):
        """Hilo para descargar todas las materias antes de abrir el dashboard"""

        def tarea():
            try:
                for fac in self.facultades:
                    # Ahora esta función ya existe y actualizará el lbl_status
                    self.log_box_login_update(f"Sincronizando: {fac}...")

                    lista = self.obtener_materias_facultad_sync(fac, headers)

                    # Guardamos en el diccionario local (cache)
                    if isinstance(lista, list) and len(lista) > 0:
                        self.cache_materias[fac] = sorted(lista)
                    else:
                        self.cache_materias[fac] = ["Error al cargar materias"]

                # ÉXITO: Registramos intento y saltamos al Dashboard
                self.after(0, lambda: self.registrar_intento_en_nube(sis, headers))
                self.after(0, self.setup_main_dashboard)

            except Exception as e:
                # Si algo falla en la red, avisamos al usuario
                self.after(
                    0,
                    lambda: self.lbl_status.configure(
                        text=f"Error de sincronización: {str(e)}", text_color="red"
                    ),
                )
                self.after(0, lambda: self.btn_ingresar.configure(state="normal"))

        # Iniciamos el hilo de carga
        threading.Thread(target=tarea, daemon=True).start()

    def log_box_login_update(self, mensaje):
        """Actualiza el texto de estado en la pantalla de login de forma segura"""
        # after(0, ...) asegura que el cambio ocurra en el hilo principal de la UI
        self.after(
            0, lambda: self.lbl_status.configure(text=mensaje, text_color="blue")
        )

    def finalizar_con_error(self, mensaje):
        """Limpia el estado en caso de fallo"""
        self.peticion_activa = False
        self.btn_ingresar.configure(state="normal", text="Verificar Acceso")
        self.lbl_status.configure(text=mensaje, text_color="red")

    def obtener_facultades_desde_api(self):
        """Obtiene la lista de facultades desde la API"""
        try:
            print(f"Obteniendo facultades desde: {URL_FACULTADES}")
            headers = {"X-API-KEY": API_KEY, "Content-Type": "application/json"}
            response = requests.get(URL_FACULTADES, headers=headers, timeout=10)

            print(f"Status code de facultades: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print(f"Respuesta completa de facultades: {data}")
                print(f"Tipo de dato recibido: {type(data)}")

                if isinstance(data, list):
                    print(f"Es una lista con {len(data)} elementos")
                    facultades = []
                    for fac in data:
                        nombre = fac.get("name", "")
                        if nombre:
                            facultades.append(nombre)
                            print(f"Facultad agregada: {nombre}")

                    print(f"Total facultades obtenidas: {len(facultades)}")
                    print(f"Lista final de facultades: {facultades}")

                    if len(facultades) > 0:
                        return facultades
                    else:
                        print("Lista vacia, usando FCYT por defecto")
                        return ["FCYT"]
                else:
                    print(f"No es una lista, es: {type(data)}")
                    return ["FCYT"]

            print(f"Error al obtener facultades, status: {response.status_code}")
            return ["FCYT"]
        except Exception as e:
            print(f"Excepcion al obtener facultades: {e}")
            import traceback

            traceback.print_exc()
            return ["FCYT"]

    def registrar_intento_en_nube(self, sis, headers):
        """Llama al endpoint de incrementar intentos cada vez que se inicia sesion"""
        if hasattr(self, "es_token") and self.es_token:
            print("> Token detectado. No se registra intento en la nube.")
            return

        try:
            payload = {"sis": sis}
            res = requests.post(
                URL_INCREMENTAR, headers=headers, json=payload, timeout=5
            )

            if res.json().get("success"):
                print(
                    f"> Intento registrado en DB. Total: {res.json().get('nrointentos')}"
                )
            else:
                print("> No se pudo incrementar el intento en la nube.")
        except Exception as e:
            print(f"> Error de conexion con el servidor: {e}")

    # ============================================================
    # PANEL TÉCNICO (Dashboard Principal)
    # ============================================================
    def setup_main_dashboard(self):
        # Limpiar el contenedor (quitar el login)
        for widget in self.container.winfo_children():
            widget.destroy()

        # Frame principal del Dashboard
        self.main_view = ctk.CTkFrame(self.container, fg_color="transparent")
        self.main_view.pack(fill="both", expand=True)

        # TiTULO PRINCIPAL
        self.lbl_main = ctk.CTkLabel(
            self.main_view,
            text="Panel de Control - Inscripcion 2026",
            font=("Roboto", 22, "bold"),
        )
        self.lbl_main.pack(pady=(15, 10))

        # ============================================================
        # SECCIoN SUPERIOR: 3 COLUMNAS
        # ============================================================
        self.frame_top = ctk.CTkFrame(self.main_view)
        self.frame_top.pack(pady=10, padx=20, fill="x")

        self.frame_top.grid_columnconfigure((0, 1, 2), weight=1)

        # ------------------------------------------------------------
        # COLUMNA 1: DATOS DEL ESTUDIANTE (BLOQUEADO)
        # ------------------------------------------------------------
        self.col_datos = ctk.CTkFrame(self.frame_top, fg_color="transparent")
        self.col_datos.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

        ctk.CTkLabel(
            self.col_datos,
            text="Datos Estudiante",
            font=("Roboto", 15, "bold"),
            text_color="#3B8ED0",
        ).pack(anchor="w", pady=5)

        # SIS (Bloqueado si es usuario, habilitado si es token)
        self.entry_sis = ctk.CTkEntry(self.col_datos, placeholder_text="Codigo SIS")
        if hasattr(self, "es_token") and self.es_token:
            # Si es token, campo habilitado y vacio para que usuario ingrese su SIS
            self.entry_sis.configure(state="normal")
        else:
            # Si es usuario normal, mostrar SIS y bloquear
            self.entry_sis.insert(0, self.sis)
            self.entry_sis.configure(state="disabled")
        self.entry_sis.pack(fill="x", pady=5)

        self.entry_pass = ctk.CTkEntry(
            self.col_datos, placeholder_text="Contraseña WebSIS", show="*"
        )
        self.entry_pass.pack(fill="x", pady=5)

        # REINSTALACIoN DE FECHA DE NACIMIENTO
        ctk.CTkLabel(
            self.col_datos, text="Fecha de Nacimiento:", font=("Roboto", 12)
        ).pack(anchor="w", pady=(5, 0))
        self.frame_fecha = ctk.CTkFrame(self.col_datos, fg_color="transparent")
        self.frame_fecha.pack(fill="x", pady=2)

        # IMPORTANTE: Usar valores con '0' a la izquierda para el WebSIS de la UMSS
        self.combo_dia = ctk.CTkComboBox(
            self.frame_fecha, values=[f"{i:02d}" for i in range(1, 32)], width=60
        )
        self.combo_dia.pack(side="left", padx=(0, 2))

        self.combo_mes = ctk.CTkComboBox(
            self.frame_fecha, values=[f"{i:02d}" for i in range(1, 13)], width=60
        )
        self.combo_mes.pack(side="left", padx=2)

        self.combo_anio = ctk.CTkComboBox(
            self.frame_fecha, values=[str(i) for i in range(1980, 2011)], width=75
        )
        self.combo_anio.pack(side="left", padx=2)

        # ComboBox de Facultades (Cargado con el array de la API)
        ctk.CTkLabel(
            self.col_datos, text="Facultad Asignada:", font=("Roboto", 12)
        ).pack(anchor="w", pady=(5, 0))
        # Le asignamos el método 'actualizar_listas_por_facultad'
        self.combo_facultad = ctk.CTkComboBox(
            self.col_datos,
            values=self.facultades,
            command=self.actualizar_listas_por_facultad,
        )
        self.combo_facultad.pack(fill="x", pady=2)

        # ------------------------------------------------------------
        # COLUMNA 2: CoDIGOS DE INSCRIPCION
        # ------------------------------------------------------------
        self.col_codigos = ctk.CTkFrame(
            self.frame_top,
            fg_color="transparent",
            border_width=1,
            border_color="#404040",
        )
        self.col_codigos.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)

        ctk.CTkLabel(
            self.col_codigos,
            text="Codigos de Inscripcion",
            font=("Roboto", 15, "bold"),
            text_color="#3B8ED0",
        ).pack(pady=5)

        self.codigos_inputs = []
        for i in range(5):
            f_cod = ctk.CTkFrame(self.col_codigos, fg_color="transparent")
            f_cod.pack(fill="x", pady=3, padx=15)
            ctk.CTkLabel(f_cod, text=f"C{i + 1}:", width=30).pack(side="left")
            entry = ctk.CTkEntry(f_cod, placeholder_text="---", justify="center")
            entry.pack(side="left", fill="x", expand=True)
            self.codigos_inputs.append(entry)

        # ------------------------------------------------------------
        # COLUMNA 3: CONTROLES TÉCNICOS
        # ------------------------------------------------------------
        self.col_tech = ctk.CTkFrame(self.frame_top, fg_color="transparent")
        self.col_tech.grid(row=0, column=2, sticky="nsew", padx=10, pady=10)

        ctk.CTkLabel(
            self.col_tech,
            text="Controles Tecnicos",
            font=("Roboto", 15, "bold"),
            text_color="#3B8ED0",
        ).pack(anchor="w", pady=5)

        self.btn_test = ctk.CTkButton(
            self.col_tech,
            text="Probar Chrome",
            fg_color="#E59110",
            command=self.accion_test_chrome,
        )
        self.btn_test.pack(fill="x", pady=5)

        self.btn_guardar = ctk.CTkButton(
            self.col_tech,
            text="Guardar Datos",
            fg_color="#2ECC71",
            command=self.accion_guardar_bd,
        )
        self.btn_guardar.pack(fill="x", pady=5)

        self.var_manual = ctk.BooleanVar(value=False)
        self.switch_manual = ctk.CTkSwitch(
            self.col_tech,
            text="Modo Manual",
            variable=self.var_manual,
            command=self.actualizar_modo_materias,
        )
        self.switch_manual.pack(pady=15, anchor="w")

        self.log_box = ctk.CTkTextbox(
            self.col_tech, height=120, text_color="green", font=("Consolas", 11)
        )
        self.log_box.pack(fill="x", pady=5)
        self.log_box.insert(
            "0.0",
            f"> SIS {self.sis} Autenticado\n> Cupo: {self.nromaterias} materias\n",
        )

        # ============================================================
        # SECCIoN INFERIOR: MATERIAS (LIMITE DINAMICO)
        # ============================================================
        self.frame_materias_header = ctk.CTkFrame(
            self.main_view, fg_color="transparent"
        )
        self.frame_materias_header.pack(fill="x", padx=20, pady=(10, 0))

        ctk.CTkLabel(
            self.frame_materias_header,
            text=" Lista de Materias",
            font=("Roboto", 18, "bold"),
        ).pack(side="left")

        # BARRA DE PROGRESO (SemAforo)
        self.progress_bar = ctk.CTkProgressBar(self.frame_materias_header, width=250)
        self.progress_bar.set(0)
        self.progress_bar.pack(side="left", padx=20)

        self.btn_add = ctk.CTkButton(
            self.frame_materias_header,
            text="+ Agregar",
            width=100,
            command=self.agregar_fila_materia,
        )
        self.btn_add.pack(side="right")

        self.scroll_materias = ctk.CTkScrollableFrame(self.main_view, height=300)
        self.scroll_materias.pack(pady=10, padx=20, fill="both", expand=True)

        self.filas_materias = []
        self.agregar_fila_materia()

        # Cargar datos automaticamente al ingresar
        self.cargar_datos_encriptados()

    # --- MÉTODOS DE SOPORTE PARA EL DASHBOARD ---

    def accion_test_chrome(self):
        """Lanza el motor de Selenium en un hilo para no congelar la ventana"""
        self.log_box.insert("end", "> Iniciando motor en segundo plano...\n")

        # Cambiar estado del boton a Procesando
        self.btn_test.configure(
            text="Procesando...", state="disabled", fg_color="#808080"
        )

        # Guardar datos antes de iniciar el motor
        self.accion_guardar_bd()

        # Programar timeout de 2 minutos para rehabilitar el boton
        self.after(120000, self.restaurar_boton_chrome)

        # Lanzamos el motor en un hilo (Thread)
        hilo_motor = threading.Thread(target=self.ejecutar_motor_hilo)
        hilo_motor.daemon = True
        hilo_motor.start()

    def restaurar_boton_chrome(self):
        """Restaura el boton de Chrome a su estado original"""
        if self.btn_test.cget("state") == "disabled":
            self.btn_test.configure(
                text="Probar Chrome", state="normal", fg_color="#E59110"
            )
            self.log_box.insert("end", "> Boton rehabilitado (timeout).\n")
            self.log_box.see("end")

    def ejecutar_motor_hilo(self):
        """Esta funcion corre fuera del hilo principal"""
        try:
            # Verificar que los datos esten listos
            if not hasattr(self, "datos_estudiante") or not hasattr(
                self, "codigos_inscripcion"
            ):
                self.after(
                    0,
                    lambda: self.log_box.insert(
                        "end", "> Error: Datos no preparados correctamente.\n"
                    ),
                )
                self.after(0, self.restaurar_boton_chrome)
                return

            # Llamamos al motor externo
            self.after(
                0,
                lambda: self.log_box.insert("end", "> Abriendo navegador Chrome...\n"),
            )
            driver = motor_inscripcion.abrir_navegador_umss(
                self.datos_estudiante, self.codigos_inscripcion
            )

            # Usamos after para actualizar el log de forma segura desde el hilo
            if driver:
                self.after(
                    0,
                    lambda: self.log_box.insert(
                        "end",
                        "> Motor finalizado con exito. Navegador permanece abierto.\n",
                    ),
                )
            else:
                self.after(
                    0,
                    lambda: self.log_box.insert(
                        "end", "> Error: No se pudo iniciar el navegador.\n"
                    ),
                )
        except Exception as e:
            error_msg = str(e)
            self.after(
                0,
                lambda msg=error_msg: self.log_box.insert(
                    "end", f"> Error en motor: {msg}\n"
                ),
            )
        finally:
            # Siempre restaurar el boton al finalizar
            self.after(0, self.restaurar_boton_chrome)
        self.after(0, lambda: self.log_box.see("end"))

    def accion_guardar_bd(self):
        """
        Captura SIS, Password y Fecha de Nacimiento para el motor de Selenium.
        Estructura nueva: [SIS, Password, Dia, Mes, Anio]
        """
        # 1. Obtener datos de los widgets
        password_websis = self.entry_pass.get()
        dia = self.combo_dia.get()
        mes = self.combo_mes.get()
        anio = self.combo_anio.get()

        # 2. Obtener SIS del campo (si es token, usuario debe haberlo ingresado)
        sis_ingresado = (
            self.entry_sis.get()
            if hasattr(self, "es_token") and self.es_token
            else self.sis
        )

        # Validar que el SIS sea numerico cuando es token
        if hasattr(self, "es_token") and self.es_token:
            if not sis_ingresado or not sis_ingresado.isdigit():
                self.log_box.insert(
                    "end", "\n> ERROR: El codigo SIS debe ser numerico\n"
                )
                self.log_box.see("end")
                return

        # 3. Array de Informacion del Estudiante (Sin Facultad)
        self.datos_estudiante = [sis_ingresado, password_websis, dia, mes, anio]

        # 3. Array de Codigos de Inscripcion (Captcha)
        self.codigos_inscripcion = [entry.get() for entry in self.codigos_inputs]

        # 4. Guardar datos encriptados
        self.guardar_datos_encriptados()

        # Feedback visual en el Log con estilo técnico
        self.log_box.insert("end", f"\n> [DATOS SINCRONIZADOS]")
        self.log_box.insert("end", f"\n> SIS: {self.datos_estudiante[0]}")
        self.log_box.insert("end", f"\n> Nacimiento: {dia}/{mes}/{anio}")
        self.log_box.insert(
            "end", f"\n> Captchas: {len(self.codigos_inscripcion)} detectados"
        )
        num_materias = len(self.filas_materias)
        self.log_box.insert("end", f"\n> Materias: {num_materias} guardadas")
        self.log_box.insert("end", f"\n> Datos guardados de forma segura")
        self.log_box.see("end")

        # Esto saldrA en tu terminal (.venv)
        print("Nuevo Array Estudiante:", self.datos_estudiante)

    def guardar_datos_encriptados(self):
        """
        Guarda los datos del estudiante, codigos de inscripcion y materias encriptados
        """
        try:
            # Capturar materias de las filas existentes
            materias_guardadas = []
            for fila in self.filas_materias:
                try:
                    materia_info = {
                        "modo": fila.controles["modo"].get(),
                        "materia": fila.controles["materia"].get(),
                        "modalidad": fila.controles["modalidad"].get(),
                        "grupo": fila.controles["grupo"].get(),
                        "practica": fila.controles["practica"].get(),
                    }
                    materias_guardadas.append(materia_info)
                except:
                    pass

            # Crear estructura de datos completa
            datos_completos = {
                "sis": self.datos_estudiante[0],
                "password": self.datos_estudiante[1],
                "dia": self.datos_estudiante[2],
                "mes": self.datos_estudiante[3],
                "anio": self.datos_estudiante[4],
                "codigos": self.codigos_inscripcion,
                "materias": materias_guardadas,
            }

            # Convertir a JSON y encriptar
            datos_json = json.dumps(datos_completos)
            datos_encriptados = cipher.encrypt(datos_json.encode())

            # Guardar en archivo
            with open(ARCHIVO_DATOS, "wb") as archivo:
                archivo.write(datos_encriptados)

            print(f"Datos guardados encriptados en {ARCHIVO_DATOS}")
            print(f"Materias guardadas: {len(materias_guardadas)}")

        except Exception as e:
            print(f"Error al guardar datos encriptados: {e}")

    def cargar_datos_encriptados(self):
        """
        Carga los datos encriptados desde el archivo si existe
        Valida que el SIS coincida con el usuario actual
        Si no coincide, elimina el archivo por seguridad
        """
        try:
            if not os.path.exists(ARCHIVO_DATOS):
                return None

            # Leer archivo encriptado
            with open(ARCHIVO_DATOS, "rb") as archivo:
                datos_encriptados = archivo.read()

            # Desencriptar y convertir desde JSON
            datos_json = cipher.decrypt(datos_encriptados).decode()
            datos_completos = json.loads(datos_json)

            # VALIDACION DE SEGURIDAD: Verificar que el SIS coincida
            if datos_completos["sis"] != self.sis:
                print(
                    f"ALERTA DE SEGURIDAD: SIS no coincide. Guardado: {datos_completos['sis']}, Actual: {self.sis}"
                )
                print("Eliminando archivo de datos por seguridad...")

                # Eliminar el archivo
                os.remove(ARCHIVO_DATOS)

                self.log_box.insert(
                    "end",
                    "> Datos de otro usuario detectados y eliminados por seguridad\n",
                )
                self.log_box.see("end")
                return None

            # Si el SIS coincide, cargar datos en los widgets
            self.entry_pass.delete(0, "end")
            self.entry_pass.insert(0, datos_completos["password"])

            self.combo_dia.set(datos_completos["dia"])
            self.combo_mes.set(datos_completos["mes"])
            self.combo_anio.set(datos_completos["anio"])

            # Cargar codigos de inscripcion
            for i, codigo in enumerate(datos_completos["codigos"]):
                if i < len(self.codigos_inputs):
                    self.codigos_inputs[i].delete(0, "end")
                    self.codigos_inputs[i].insert(0, codigo)

            # Cargar materias si existen
            if "materias" in datos_completos and datos_completos["materias"]:
                # Limpiar filas existentes primero
                for fila in self.filas_materias[:]:
                    fila.destroy()
                self.filas_materias.clear()

                # Recrear filas con los datos guardados
                for materia_info in datos_completos["materias"]:
                    self.agregar_fila_materia()
                    fila = self.filas_materias[-1]

                    try:
                        # Cargar modo (Inscribir/Cambiar)
                        fila.controles["modo"].set(
                            materia_info.get("modo", "Inscribir")
                        )

                        # Cargar materia
                        if isinstance(fila.controles["materia"], ctk.CTkComboBox):
                            fila.controles["materia"].set(
                                materia_info.get("materia", "")
                            )
                        else:
                            fila.controles["materia"].delete(0, "end")
                            fila.controles["materia"].insert(
                                0, materia_info.get("materia", "")
                            )

                        # Cargar modalidad (Normal/Mesa)
                        fila.controles["modalidad"].set(
                            materia_info.get("modalidad", "Normal")
                        )

                        # Cargar grupo teorico
                        fila.controles["grupo"].delete(0, "end")
                        fila.controles["grupo"].insert(0, materia_info.get("grupo", ""))

                        # Cargar grupo practico
                        fila.controles["practica"].delete(0, "end")
                        fila.controles["practica"].insert(
                            0, materia_info.get("practica", "")
                        )
                    except Exception as e:
                        print(f"Error al cargar materia: {e}")

                num_materias = len(datos_completos["materias"])
                self.log_box.insert("end", f"> {num_materias} materias cargadas\n")

            self.log_box.insert("end", "> Datos cargados correctamente\n")
            self.log_box.see("end")

            print("Datos cargados desde archivo encriptado")
            return datos_completos

        except Exception as e:
            print(f"Error al cargar datos encriptados: {e}")
            return None

    def actualizar_modo_materias(self):
        """Redibuja dinAmicamente las materias al cambiar el switch manual"""
        es_manual = self.var_manual.get()
        self.log_box.insert(
            "end", f"> Modo Manual: {'Activado' if es_manual else 'Desactivado'}\n"
        )

        # Limpiamos el scroll y reiniciamos las filas para evitar conflictos de widgets
        for fila in self.filas_materias:
            fila.destroy()
        self.filas_materias.clear()
        self.agregar_fila_materia()

    def agregar_fila_materia(self):
        if len(self.filas_materias) >= self.nromaterias:
            self.log_box.insert(
                "end", f"> Cupo mAximo de {self.nromaterias} alcanzado.\n"
            )
            return

        fila = ctk.CTkFrame(self.scroll_materias)
        fila.pack(pady=3, fill="x")

        # --- DATOS DE LA MATERIA ---
        combo_modo = ctk.CTkComboBox(fila, values=["Inscribir", "Cambiar"], width=90)
        combo_modo.pack(side="left", padx=2)

        if self.var_manual.get():
            materia_input = ctk.CTkEntry(
                fila, placeholder_text="Nombre Materia", width=160
            )
        else:
            # --- LOGICA DE BUSQUEDA EN TIEMPO REAL ---
            fac_actual = self.combo_facultad.get()
            materias_disponibles = self.cache_materias.get(fac_actual, ["No hay datos"])

            # Crear ComboBox con autocompletado
            materia_input = ctk.CTkComboBox(
                fila, values=materias_disponibles, width=160
            )

            # Habilitar escritura y busqueda en tiempo real
            materia_input.configure(state="normal")
            entry_interno = materia_input._entry
            entry_interno.bind(
                "<KeyRelease>",
                lambda e, combo=materia_input, lista=materias_disponibles: (
                    self.filtrar_materias(combo, lista)
                ),
            )

        materia_input.pack(side="left", padx=2)

        # Nueva opción de Modalidad (Normal/Mesa)
        combo_modalidad = ctk.CTkComboBox(fila, values=["Normal", "Mesa"], width=85)
        combo_modalidad.pack(side="left", padx=2)

        entry_gr = ctk.CTkEntry(fila, placeholder_text="Gr", width=35)
        entry_gr.pack(side="left", padx=2)
        entry_pr = ctk.CTkEntry(fila, placeholder_text="Pr", width=35)
        entry_pr.pack(side="left", padx=2)

        # --- BOTONES DE ACCIoN (TEXTO) ---
        # Llenar (Fase 1)
        btn_m_fill = ctk.CTkButton(
            fila,
            text="Llenar",
            width=55,
            fg_color="#1F6AA5",
            command=lambda f=fila: self.ejecutar_fase1_fila(f),
        )
        btn_m_fill.pack(side="left", padx=2)

        # Entrar (Fase 2) - Desactivado por defecto
        btn_m_go = ctk.CTkButton(
            fila,
            text="Entrar",
            width=55,
            fg_color="#248232",
            state="disabled",
            command=lambda f=fila: self.ejecutar_fase2_fila(f),
        )
        btn_m_go.pack(side="left", padx=2)

        # OCR
        btn_ocr = ctk.CTkButton(
            fila,
            text="Auto OCR",
            width=70,
            fg_color="#E59110",
            command=lambda f=fila: self.ejecutar_ocr_fila(f),
        )
        btn_ocr.pack(side="left", padx=2)

        # Cancelar - Desactivado por defecto
        btn_cancel = ctk.CTkButton(
            fila,
            text="Cancelar",
            width=65,
            fg_color="#555555",
            state="disabled",
            command=lambda f=fila: self.cancelar_proceso_fila(f),
        )
        btn_cancel.pack(side="left", padx=2)

        # Borrar
        btn_del = ctk.CTkButton(
            fila,
            text="Borrar",
            width=50,
            fg_color="#A51F1F",
            command=lambda f=fila: self.eliminar_fila_materia(f),
        )
        btn_del.pack(side="left", padx=2)

        # Barra de progreso individual
        progreso_fila = ctk.CTkProgressBar(fila, width=80)
        progreso_fila.set(0)
        progreso_fila.pack(side="left", padx=10)

        # DICCIONARIO DE CONTROL (Estandarizado a 'controles')
        fila.controles = {
            "modo": combo_modo,
            "materia": materia_input,
            "modalidad": combo_modalidad,
            "grupo": entry_gr,
            "practica": entry_pr,
            "btn_llenar": btn_m_fill,
            "btn_entrar": btn_m_go,
            "btn_ocr": btn_ocr,
            "btn_cancelar": btn_cancel,
            "btn_borrar": btn_del,
            "progreso": progreso_fila,
            "driver": None,
        }

        self.filas_materias.append(fila)

    def filtrar_materias(self, combobox, lista_completa):
        """Filtra las materias en tiempo real mientras el usuario escribe"""
        texto_busqueda = combobox.get().upper()

        if not texto_busqueda:
            # Si no hay texto, mostrar todas las materias
            combobox.configure(values=lista_completa)
        else:
            # Filtrar materias que contengan el texto
            materias_filtradas = [
                m for m in lista_completa if texto_busqueda in m.upper()
            ]

            if materias_filtradas:
                combobox.configure(values=materias_filtradas)
            else:
                combobox.configure(values=["No se encontraron coincidencias"])

    def eliminar_fila_materia(self, frame):
        """Elimina la fila y cierra su driver si existe"""
        # Acceso corregido al diccionario 'controles'
        if frame.controles["driver"]:
            try:
                frame.controles["driver"].quit()
            except:
                pass

        frame.destroy()
        if frame in self.filas_materias:
            self.filas_materias.remove(frame)

    def actualizar_progreso(self, valor):
        self.progress_bar.set(valor)
        if valor < 0.4:
            self.progress_bar.configure(progress_color="red")
        elif valor < 0.8:
            self.progress_bar.configure(progress_color="yellow")
        else:
            self.progress_bar.configure(progress_color="green")

    def obtener_materias_facultad_sync(self, nombre_facultad, headers):
        """Consulta la API y devuelve la lista de nombres ordenada"""
        import requests

        url = os.getenv("URL_MATERIAS_POR_NOMBRE")
        try:
            params = {"nombre": nombre_facultad}
            response = requests.get(url, headers=headers, params=params, timeout=10)
            res_data = response.json()
            if res_data.get("success"):
                # Obtenemos los nombres y los ORDENAMOS alfabéticamente
                materias = [m["name"] for m in res_data.get("materias", [])]
                return sorted(materias)  # <--- Orden A-Z para facilitar el scroll
        except Exception as e:
            print(f"Error en {nombre_facultad}: {e}")
        return ["Error al cargar"]

    # ============================================================
    # LoGICA DE ESTADOS Y EJECUCIoN POR FILA
    # ============================================================

    def ejecutar_fase1_fila(self, fila):
        """Fase 1: Bloquea todo excepto Cancelar. Activa Entrar al finalizar."""
        c = fila.controles
        # Bloqueos de seguridad
        c["btn_llenar"].configure(state="disabled")
        c["btn_ocr"].configure(state="disabled")
        c["btn_borrar"].configure(state="disabled")
        c["btn_cancelar"].configure(state="normal")

        if not hasattr(self, "datos_estudiante"):
            self.accion_guardar_bd()

        def tarea():
            try:
                # El motor abre el navegador y llena SIS/PASS/FECHA
                driver = motor_inscripcion.iniciar_fase1_manual(self.datos_estudiante)
                c["driver"] = driver
                # Habilitamos Fase 2 y actualizamos progreso (Rojo)
                self.after(0, lambda: c["btn_entrar"].configure(state="normal"))
                self.after(0, lambda: self.actualizar_progreso_fila(fila, 0.3))
                self.after(
                    0,
                    lambda: self.log_box.insert(
                        "end", "> Fase 1 OK. Ingresa el captcha.\n"
                    ),
                )
            except Exception as e:
                self.after(0, lambda: self.cancelar_proceso_fila(fila))
                self.after(
                    0, lambda: self.log_box.insert("end", f"> Error Fase 1: {str(e)}\n")
                )

        threading.Thread(target=tarea, daemon=True).start()

    def ejecutar_fase2_fila(self, fila):
        """Fase 2: Ejecuta el login final y procede a la inscripción. El driver ya existe desde Fase 1."""
        c = fila.controles
        c["btn_entrar"].configure(state="disabled")

        # Recolectar datos de la materia para esta fila
        datos_materia = {
            "modo": c["modo"].get(),
            "materia": c["materia"].get(),
            "modalidad": c["modalidad"].get(),
            "grupo": c["grupo"].get(),
            "practica": c["practica"].get(),
        }

        # Asegurarse de que los códigos de inscripción estén actualizados
        self.codigos_inscripcion = [entry.get() for entry in self.codigos_inputs]

        def tarea():
            try:
                # Llamada al motor con la lógica completa de inscripción
                exito = motor_inscripcion.iniciar_fase2_inscripcion(
                    c["driver"], datos_materia, self.codigos_inscripcion
                )

                if exito:
                    self.after(0, lambda: self.actualizar_progreso_fila(fila, 1.0))
                    self.after(
                        0,
                        lambda: self.log_box.insert(
                            "end",
                            f"> Inscripción exitosa: {datos_materia['materia']}\n",
                        ),
                    )
                else:
                    self.after(0, lambda: self.actualizar_progreso_fila(fila, 0.6))
                    self.after(
                        0,
                        lambda: self.log_box.insert(
                            "end",
                            f"> Fallo en inscripción de {datos_materia['materia']}. Revisa el navegador.\n",
                        ),
                    )
            except Exception as e:
                self.after(
                    0, lambda: self.log_box.insert("end", f"> Error Fase 2: {str(e)}\n")
                )

        threading.Thread(target=tarea, daemon=True).start()

    def ejecutar_ocr_fila(self, fila):
        """Modo OCR: Bloquea Fases 1 y 2, Borrar, y activa Cancelar."""
        c = fila.controles
        c["btn_llenar"].configure(state="disabled")
        c["btn_entrar"].configure(state="disabled")
        c["btn_ocr"].configure(state="disabled")
        c["btn_borrar"].configure(state="disabled")
        c["btn_cancelar"].configure(state="normal")

        if not hasattr(self, "datos_estudiante"):
            self.accion_guardar_bd()

        # Recolectar datos de la materia
        datos_materia = {
            "modo": c["modo"].get(),
            "materia": c["materia"].get(),
            "modalidad": c["modalidad"].get(),
            "grupo": c["grupo"].get(),
            "practica": c["practica"].get(),
        }

        def tarea():
            try:
                # Login automático completo + Inscripción
                driver = motor_inscripcion.abrir_navegador_umss(self.datos_estudiante)
                c["driver"] = driver

                # Una vez logueado con OCR, procedemos a la inscripción (Fase 2)
                # En modo OCR, asumimos que los códigos manuales no son necesarios
                # o se manejan de forma distinta, pero por consistencia los pasamos
                self.codigos_inscripcion = [
                    entry.get() for entry in self.codigos_inputs
                ]

                exito = motor_inscripcion.iniciar_fase2_inscripcion(
                    driver, datos_materia, self.codigos_inscripcion
                )

                if exito:
                    self.after(0, lambda: self.actualizar_progreso_fila(fila, 1.0))
                    self.after(
                        0,
                        lambda: self.log_box.insert(
                            "end",
                            f"> OCR + Inscripción OK: {datos_materia['materia']}\n",
                        ),
                    )
                else:
                    self.after(0, lambda: self.actualizar_progreso_fila(fila, 0.7))
                    self.after(
                        0,
                        lambda: self.log_box.insert(
                            "end",
                            f"> OCR OK, pero falló inscripción de {datos_materia['materia']}.\n",
                        ),
                    )
            except Exception as e:
                self.after(0, lambda: self.cancelar_proceso_fila(fila))
                self.after(
                    0, lambda: self.log_box.insert("end", f"> Error OCR: {str(e)}\n")
                )

        threading.Thread(target=tarea, daemon=True).start()

    def cancelar_proceso_fila(self, fila):
        """Cierra el navegador y restablece la interfaz al estado inicial."""
        c = fila.controles
        if c["driver"]:
            try:
                c["driver"].quit()
                c["driver"] = None
            except:
                pass
        self.limpiar_estado_fila(fila)
        self.log_box.insert("end", "> Proceso detenido y controles desbloqueados.\n")

    def limpiar_estado_fila(self, fila):
        """Reset total de botones y progreso de la fila."""
        c = fila.controles
        c["btn_llenar"].configure(state="normal")
        c["btn_entrar"].configure(state="disabled")
        c["btn_ocr"].configure(state="normal")
        c["btn_cancelar"].configure(state="disabled")
        c["btn_borrar"].configure(state="normal")
        c["progreso"].set(0)

    def actualizar_progreso_fila(self, fila, valor):
        """Actualiza la barra de la fila con colores tipo semAforo."""
        p = fila.controles["progreso"]
        p.set(valor)
        if valor < 0.4:
            p.configure(progress_color="red")
        elif valor < 0.8:
            p.configure(progress_color="yellow")
        else:
            p.configure(progress_color="green")

    def actualizar_listas_por_facultad(self, facultad_seleccionada):
        """Refresca los ComboBox de todas las materias según la facultad elegida"""
        self.log_box.insert(
            "end", f"> Actualizando listas para: {facultad_seleccionada}\n"
        )

        # 1. Obtener la nueva lista del cache local (Zero Latency)
        nuevas_materias = self.cache_materias.get(
            facultad_seleccionada, ["No hay datos"]
        )

        # 2. Recorrer cada fila de materia activa
        for fila in self.filas_materias:
            # Recuperamos el widget que guarda la materia
            materia_widget = fila.controles.get("materia")

            # Solo actualizamos si es un ComboBox (en modo manual es un Entry)
            if isinstance(materia_widget, ctk.CTkComboBox):
                materia_widget.configure(values=nuevas_materias)

                # Opcional: Resetear la selección al primer elemento de la nueva lista
                if nuevas_materias:
                    materia_widget.set(nuevas_materias[0])
                else:
                    materia_widget.set("Sin materias")

        self.log_box.insert(
            "end", f"> {len(self.filas_materias)} filas actualizadas.\n"
        )


if __name__ == "__main__":
    app = AppInscripcion()
    app.mainloop()
