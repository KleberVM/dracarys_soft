import io
import logging
import shutil
import threading
import time

import requests
from selenium import webdriver
from selenium.common.exceptions import (
    NoAlertPresentException,
    NoSuchElementException,
    TimeoutException,
    WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("motor_inscripcion.log"), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

URL_WEBSIS = "https://websis.umss.edu.bo/serv_estudiantes.asp"
URL_OFERTA = (
    "https://websis.umss.edu.bo/stud_AnadirMaterias.asp?servicio=s&codSer=STUD&idCat=39"
)
URL_INSCRITAS = "https://websis.umss.edu.bo/stud_inscripcion.asp?codSer=STUD&idCat=39"
URL_CODIGOS = (
    "https://websis.umss.edu.bo/stud_loginInscripcion.asp?codser=STUD&idcat=39"
)


def abrir_navegador_umss(datos, codigos_inscripcion=None):
    """
    Inicia Chrome y reintenta el login hasta llegar a stud_main.asp
    Estructura datos: [SIS, Pass, Dia, Mes, Anio]
    codigos_inscripcion: lista de códigos (opcional)
    """
    logger.info("Iniciando configuracion de Chrome...")

    chrome_options = Options()
    chrome_options.add_argument("--incognito")
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.page_load_strategy = "normal"

    driver = None
    try:
        logger.info("Buscando ChromeDriver...")
        import shutil

        # Primero buscar en el sistema
        chromedriver_path = shutil.which("chromedriver")

        if chromedriver_path:
            logger.info(f"ChromeDriver encontrado en: {chromedriver_path}")
            service = Service(chromedriver_path)
        else:
            # Solo si no existe, descargarlo
            logger.info("ChromeDriver no encontrado. Descargando...")
            try:
                service = Service(ChromeDriverManager().install())
                logger.info(
                    "ChromeDriver descargado. Las proximas ejecuciones seran rapidas."
                )
            except Exception as e:
                logger.warning(f"Error al instalar ChromeDriver: {e}")
                service = None

        logger.info("Iniciando navegador Chrome...")
        try:
            if service:
                driver = webdriver.Chrome(service=service, options=chrome_options)
            else:
                driver = webdriver.Chrome(options=chrome_options)
            logger.info("Navegador Chrome iniciado correctamente")
            time.sleep(1)
        except Exception as e:
            logger.error(f"Error al iniciar Chrome: {e}")
            raise

        intento_actual = 0
        logueado = False

        logger.info(f"Navegando a {URL_WEBSIS}")
        driver.get(URL_WEBSIS)

        # Reintentar hasta lograr llegar a stud_main.asp
        while not logueado:
            intento_actual += 1
            logger.info(f"Intento de Login #{intento_actual}...")

            try:
                wait = WebDriverWait(driver, 10)

                # Verificar si ya estamos en la página principal
                if "stud_main.asp" in driver.current_url:
                    logger.info("Ya estamos en stud_main.asp. Login exitoso!")
                    logueado = True
                    break

                # Si no estamos en la página de login, volver
                if "serv_estudiantes.asp" not in driver.current_url:
                    logger.warning("No estamos en la página de login. Regresando...")
                    driver.get(URL_WEBSIS)
                    time.sleep(2)
                    continue

                sis_input = wait.until(EC.element_to_be_clickable((By.ID, "idCuenta")))

                sis_input.clear()
                sis_input.send_keys(datos[0])

                pass_input = driver.find_element(By.ID, "idContrasena")
                pass_input.clear()
                pass_input.send_keys(datos[1])

                Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
                Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
                Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])

                captcha_element = wait.until(
                    EC.visibility_of_element_located((By.XPATH, "//img[@alt='imagen']"))
                )
                img_bytes = captcha_element.screenshot_as_png

                codigo_ocr = leer_ocr_api(img_bytes)
                logger.info(f"OCR detecto: {codigo_ocr}")

                input_captcha = driver.find_element(By.ID, "idCodigo")
                input_captcha.clear()
                input_captcha.send_keys(codigo_ocr)

                driver.find_element(By.ID, "idBtnSubmit").click()

                time.sleep(3)

                # Verificar si llegamos a stud_main.asp
                if "stud_main.asp" in driver.current_url:
                    logger.info("Login exitoso! Llegamos a stud_main.asp")
                    logueado = True
                    break

                # Verificar si hay errores de captcha
                errores = driver.find_elements(
                    By.XPATH, "//*[contains(text(), 'incorrecto')]"
                )
                if len(errores) > 0:
                    logger.warning("Captcha incorrecto. Reintentando...")
                    driver.get(URL_WEBSIS)
                    time.sleep(2)
                else:
                    # Puede que el servidor esté procesando, esperar un poco más
                    time.sleep(2)
                    if "stud_main.asp" in driver.current_url:
                        logger.info("Login exitoso! Llegamos a stud_main.asp")
                        logueado = True
                    else:
                        logger.warning(
                            f"URL actual: {driver.current_url}. No llegamos a stud_main.asp. Reintentando..."
                        )
                        driver.get(URL_WEBSIS)
                        time.sleep(2)

            except Exception as e:
                logger.error(f"Error en intento #{intento_actual}: {e}")
                logger.info("Reintentando desde el inicio...")
                driver.get(URL_WEBSIS)
                time.sleep(2)

        logger.info(
            "Navegador permanece abierto. El usuario puede continuar manualmente."
        )
        return driver

    except Exception as e:
        logger.error(f"Error critico en abrir_navegador_umss: {e}", exc_info=True)
        if driver:
            logger.info(
                "Navegador creado pero con errores. Permanece abierto para uso manual."
            )
            return driver
        else:
            logger.error("No se pudo crear el navegador.")
            return None


def verificar_necesita_relogin(driver):
    """Verifica si el sistema nos boto a la pagina de login"""
    try:
        current_url = driver.current_url
        if "serv_estudiantes.asp" in current_url:
            logger.warning("Sistema nos boto a la pagina de login")
            return True
        return False
    except Exception as e:
        logger.error(f"Error al verificar URL: {e}")
        return False


def verificar_elementos_pagina(driver, elementos_requeridos):
    """Verifica que los elementos necesarios existan en la pagina"""
    try:
        for elemento_id in elementos_requeridos:
            try:
                driver.find_element(By.ID, elemento_id)
            except NoSuchElementException:
                logger.warning(f"Elemento '{elemento_id}' no encontrado en la pagina")
                return False
        return True
    except Exception as e:
        logger.error(f"Error al verificar elementos: {e}")
        return False


def realizar_login_completo(driver, datos):
    """Realiza el proceso completo de login con OCR"""
    try:
        logger.info("Realizando login completo...")

        # Navegar a la pagina de login
        driver.get(URL_WEBSIS)
        time.sleep(2)

        wait = WebDriverWait(driver, 10)

        # Llenar SIS
        sis_input = wait.until(EC.element_to_be_clickable((By.ID, "idCuenta")))
        sis_input.clear()
        sis_input.send_keys(datos[0])

        # Llenar contraseña
        pass_input = driver.find_element(By.ID, "idContrasena")
        pass_input.clear()
        pass_input.send_keys(datos[1])

        # Llenar fecha
        Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
        Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
        Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])

        # Capturar y resolver captcha
        captcha_element = wait.until(
            EC.visibility_of_element_located((By.XPATH, "//img[@alt='imagen']"))
        )
        img_bytes = captcha_element.screenshot_as_png
        codigo_ocr = leer_ocr_api(img_bytes)
        logger.info(f"OCR detecto: {codigo_ocr}")

        # Llenar captcha
        input_captcha = driver.find_element(By.ID, "idCodigo")
        input_captcha.clear()
        input_captcha.send_keys(codigo_ocr)

        # Enviar formulario
        driver.find_element(By.ID, "idBtnSubmit").click()
        time.sleep(3)

        # Verificar si llego a stud_main.asp
        if "stud_main.asp" in driver.current_url:
            logger.info("Login exitoso!")
            return True
        else:
            logger.warning(f"Login no exitoso. URL actual: {driver.current_url}")
            return False

    except Exception as e:
        logger.error(f"Error en realizar_login_completo: {e}")
        return False


def leer_ocr_api(img_bytes):
    try:
        url = "https://api.easyocr.org/ocr"
        files = {"file": ("captcha.png", io.BytesIO(img_bytes), "image/png")}
        resp = requests.post(url, files=files, timeout=10)
        data = resp.json()

        if "words" in data and len(data["words"]) > 0:
            return data["words"][0].get("text", "").strip().upper()
        return "FAIL"
    except Exception as e:
        logger.error(f"Error en OCR API: {e}")
        return "ERROR_CONEXION"


def iniciar_fase1_manual(datos):
    """Fase 1: Abre navegador y llena datos básicos"""
    options = Options()
    options.add_argument("--incognito")
    options.page_load_strategy = "eager"

    try:
        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()), options=options
        )
        driver.get(URL_WEBSIS)

        wait = WebDriverWait(driver, 10)
        wait.until(EC.presence_of_element_located((By.ID, "idCuenta"))).send_keys(
            datos[0]
        )
        driver.find_element(By.ID, "idContrasena").send_keys(datos[1])
        Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
        Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
        Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])

        driver.find_element(By.ID, "idCodigo").click()
        return driver
    except Exception as e:
        logger.error(f"Error en Fase 1: {e}")
        raise e


def iniciar_fase2_inscripcion(
    driver, datos_materia, codigos_inscripcion, datos_login=None
):
    """
    Fase 2 completa: Login final -> Manejo de Códigos -> Inscripción de Materia
    Incluye bucle de reintento para esperar la apertura del sistema.
    datos_login: [SIS, Pass, Dia, Mes, Anio] - para re-login si es necesario
    """
    try:
        logger.info(f"Iniciando Fase 2 para: {datos_materia['materia']}")

        # 1. Verificar si nos botaron al login y necesitamos re-loguearnos
        if verificar_necesita_relogin(driver):
            logger.warning("Sistema nos boto al login. Re-autenticando...")
            if datos_login:
                if not realizar_login_completo(driver, datos_login):
                    logger.error("Re-login fallo. Abortando Fase 2.")
                    return False
                logger.info("Re-login exitoso. Continuando...")
            else:
                logger.error("No hay datos de login para re-autenticar")
                return False

        # 2. Verificar si estamos en la pantalla de login y hacer click si es necesario
        try:
            if "serv_estudiantes.asp" in driver.current_url:
                btn_login = driver.find_element(By.ID, "idBtnSubmit")
                if btn_login.is_enabled():
                    btn_login.click()
                    logger.info("Click en 'Ingresar' realizado.")
                    time.sleep(1)
        except Exception:
            pass

        apertura = False
        intentos_apertura = 0
        max_intentos_apertura = 1000

        while not apertura and intentos_apertura < max_intentos_apertura:
            intentos_apertura += 1
            try:
                # Verificar estado del driver antes de operar
                if not driver.service.is_connectable():
                    logger.error("El navegador parece estar cerrado.")
                    return False

                current_url = driver.current_url
                logger.info(
                    f"Estado Fase 2 (Intento {intentos_apertura}): {current_url}"
                )

                # CASO 1: Seguimos en Login - Re-autenticar
                if "serv_estudiantes.asp" in current_url:
                    logger.warning("Sistema nos regreso al login. Re-autenticando...")
                    if datos_login:
                        if realizar_login_completo(driver, datos_login):
                            logger.info("Re-login exitoso. Continuando...")
                            continue
                        else:
                            logger.error("Re-login fallo. Reintentando...")
                            time.sleep(2)
                    else:
                        logger.error("No hay datos de login disponibles")
                        return False

                # CASO 2: Pantalla de Códigos (Captcha de texto)
                elif "loginInscripcion" in current_url:
                    # Verificar que los elementos existan
                    elementos_codigos = ["idInput1", "idInput2", "idBtnSubmit"]
                    if not verificar_elementos_pagina(driver, elementos_codigos):
                        logger.warning("Elementos no encontrados. Recargando pagina...")
                        driver.refresh()
                        time.sleep(2)
                        continue

                    logger.info("Pantalla de códigos detectada. Intentando resolver...")
                    if manejar_codigos_inscripcion(driver, codigos_inscripcion):
                        time.sleep(1)
                    else:
                        logger.warning("No se pudieron manejar codigos. Recargando...")
                        driver.refresh()
                        time.sleep(2)

                # CASO 3: Adición de Materias (Oferta)
                elif "AnadirMaterias" in current_url:
                    # Verificar que la pagina tenga contenido valido
                    try:
                        driver.find_element(By.XPATH, "//table")
                        logger.info("Sistema abierto (Oferta). Procediendo.")
                        apertura = True
                        break
                    except NoSuchElementException:
                        logger.warning("Pagina sin contenido. Recargando...")
                        driver.refresh()
                        time.sleep(2)

                # CASO 4: Materias Inscritas
                elif "inscripcion" in current_url:
                    # Verificar que la pagina tenga contenido valido
                    try:
                        driver.find_element(By.XPATH, "//table")
                        logger.info("Sistema abierto (Inscritas). Procediendo.")
                        apertura = True
                        break
                    except NoSuchElementException:
                        logger.warning("Pagina sin contenido. Recargando...")
                        driver.refresh()
                        time.sleep(2)

                # CASO 5: Otra URL o Error
                else:
                    logger.warning(
                        "URL desconocida. Reintentando navegación a Códigos..."
                    )
                    driver.get(URL_CODIGOS)
                    time.sleep(2)

            except (WebDriverException, ConnectionError) as e:
                msg = str(e).lower()
                if (
                    "invalid session" in msg
                    or "closed" in msg
                    or "connection refused" in msg
                ):
                    logger.error(
                        "Conexión con el navegador perdida. Deteniendo proceso."
                    )
                    return False
                logger.warning(f"Error recuperable en bucle: {e}")
                time.sleep(2)
            except Exception as e:
                logger.error(f"Error inesperado en bucle: {e}")
                time.sleep(2)

        if not apertura:
            logger.error("No se pudo entrar al sistema tras varios intentos.")
            return False

        # 4. Procesar según modo: Inscribir o Cambiar
        if datos_materia["modo"] == "Inscribir":
            return procesar_inscripcion_materia(driver, datos_materia)
        else:
            return procesar_cambio_grupo(driver, datos_materia)

    except Exception as e:
        logger.error(f"Error crítico en iniciar_fase2_inscripcion: {e}")
        return False


def manejar_codigos_inscripcion(driver, codigos):
    """Ingresa los códigos 1: y 2: basados en la lista proporcionada"""
    try:
        if not codigos or len(codigos) < 5:
            logger.error("Lista de códigos incompleta o vacía.")
            return False

        wait = WebDriverWait(driver, 5)

        # Estrategia robusta: Buscar inputs y luego sus etiquetas relativas
        try:
            input1 = wait.until(EC.presence_of_element_located((By.ID, "idInput1")))
            input2 = driver.find_element(By.ID, "idInput2")

            # Websis suele poner el label en la celda anterior: <td><span>1:</span></td><td><input...></td>
            label1_elem = input1.find_element(
                By.XPATH, "./../preceding-sibling::td//span"
            )
            label2_elem = input2.find_element(
                By.XPATH, "./../preceding-sibling::td//span"
            )

            label1_text = label1_elem.text.strip().replace(":", "")
            label2_text = label2_elem.text.strip().replace(":", "")

        except Exception:
            # Fallback a XPath absoluto si la estructura relativa falla (aunque es raro)
            logger.warning(
                "Fallo detección relativa de etiquetas. Intentando absoluta..."
            )
            label1_text = (
                driver.find_element(
                    By.XPATH,
                    "/html/body/div[5]/div/div[1]/table/tbody/tr/td/form/table/tbody/tr[1]/td[1]/span",
                )
                .text.strip()
                .replace(":", "")
            )
            label2_text = (
                driver.find_element(
                    By.XPATH,
                    "/html/body/div[5]/div/div[1]/table/tbody/tr/td/form/table/tbody/tr[2]/td[1]/span",
                )
                .text.strip()
                .replace(":", "")
            )

        if not label1_text.isdigit() or not label2_text.isdigit():
            logger.error(
                f"Etiquetas de código no numéricas: '{label1_text}', '{label2_text}'"
            )
            return False

        idx1 = int(label1_text) - 1
        idx2 = int(label2_text) - 1

        logger.info(f"Pide códigos {idx1 + 1} y {idx2 + 1}. Enviando...")

        driver.find_element(By.ID, "idInput1").send_keys(codigos[idx1])
        driver.find_element(By.ID, "idInput2").send_keys(codigos[idx2])

        driver.find_element(By.ID, "idBtnSubmit").click()
        return True
    except Exception as e:
        logger.error(f"Error en manejar_codigos_inscripcion: {e}")
        return False


def procesar_inscripcion_materia(driver, datos, datos_login=None):
    """Busca la materia en oferta e inscribe"""
    try:
        # Verificar si necesitamos re-login antes de procesar
        if verificar_necesita_relogin(driver):
            logger.warning("Re-login necesario antes de inscribir materia")
            if datos_login and realizar_login_completo(driver, datos_login):
                logger.info("Re-login exitoso")
            else:
                logger.error("Re-login fallo")
                return False

        driver.get(URL_OFERTA)
        wait = WebDriverWait(driver, 10)

        # Verificar que la pagina cargo correctamente
        intentos_carga = 0
        while intentos_carga < 3:
            try:
                tabla = wait.until(
                    EC.presence_of_element_located((By.XPATH, "//table"))
                )
                break
            except TimeoutException:
                logger.warning("Tabla no encontrada. Recargando pagina...")
                driver.refresh()
                time.sleep(2)
                intentos_carga += 1

        if intentos_carga >= 3:
            logger.error("No se pudo cargar la pagina de oferta correctamente")
            return False

        # Buscar la fila de la materia
        materia_nombre = datos["materia"].upper()
        tabla = wait.until(
            EC.presence_of_element_located((By.XPATH, "/html/body/div[5]/div[2]/table"))
        )
        filas = tabla.find_elements(By.TAG_NAME, "tr")

        fila_encontrada = None
        for fila in filas:
            if materia_nombre in fila.text.upper():
                fila_encontrada = fila
                break

        if not fila_encontrada:
            logger.error(f"Materia {materia_nombre} no encontrada en la oferta.")
            return False

        # Seleccionar Modalidad (Mesa si es requerido)
        if datos["modalidad"] == "Mesa":
            try:
                select_mod = Select(fila_encontrada.find_element(By.TAG_NAME, "select"))
                # Buscar opción que diga Mesa
                for opt in select_mod.options:
                    if "MESA" in opt.text.upper():
                        select_mod.select_by_visible_text(opt.text)
                        break
            except NoSuchElementException:
                logger.error(f"La materia {materia_nombre} no tiene opción de Mesa.")
                return False

        # Click en Inscribir (botón de la fila)
        fila_encontrada.find_element(By.TAG_NAME, "button").click()

        # 5. Seleccionar Grupos
        return seleccionar_grupos(driver, datos["grupo"], datos["practica"])

    except Exception as e:
        logger.error(f"Error en procesar_inscripcion_materia: {e}")
        return False


def procesar_cambio_grupo(driver, datos, datos_login=None):
    """Busca la materia inscrita y cambia el grupo"""
    try:
        # Verificar si necesitamos re-login
        if verificar_necesita_relogin(driver):
            logger.warning("Re-login necesario antes de cambiar grupo")
            if datos_login and realizar_login_completo(driver, datos_login):
                logger.info("Re-login exitoso")
            else:
                logger.error("Re-login fallo")
                return False

        if "inscripcion" not in driver.current_url:
            driver.get(URL_INSCRITAS)

        # Verificar que la pagina cargo correctamente
        intentos_carga = 0
        while intentos_carga < 3:
            try:
                wait = WebDriverWait(driver, 10)
                wait.until(EC.presence_of_element_located((By.XPATH, "//table")))
                break
            except TimeoutException:
                logger.warning("Tabla no encontrada. Recargando pagina...")
                driver.refresh()
                time.sleep(2)
                intentos_carga += 1

        if intentos_carga >= 3:
            logger.error("No se pudo cargar la pagina de inscritas correctamente")
            return False

        wait = WebDriverWait(driver, 10)

        materia_nombre = datos["materia"].strip().upper()
        logger.info(f"Buscando materia inscrita para cambio: {materia_nombre}")

        # Websis usa tablas con clases específicas a veces
        # Estrategia robusta: Buscar todas las filas y limpiar espacios
        # Intentamos ser más específicos con la tabla si es posible
        try:
            # Buscamos la tabla que contiene el encabezado de "Materia" o similar
            tabla = wait.until(
                EC.presence_of_element_located(
                    (
                        By.XPATH,
                        "//table[.//th[contains(text(), 'Materia')] or .//td[contains(text(), 'Materia')]]",
                    )
                )
            )
        except:
            # Fallback a cualquier tabla si la específica falla
            tabla = wait.until(EC.presence_of_element_located((By.XPATH, "//table")))

        filas = tabla.find_elements(By.TAG_NAME, "tr")

        logger.info(f"Analizando {len(filas)} filas en la tabla de inscritas...")

        fila_encontrada = None
        materias_vistas = []

        for fila in filas:
            # Limpieza profunda de texto: quitar saltos, tabs, y normalizar espacios múltiples
            texto_raw = fila.text
            if not texto_raw:
                continue

            texto_fila = " ".join(texto_raw.upper().split())
            materias_vistas.append(texto_fila)

            # Búsqueda parcial más flexible
            if materia_nombre in texto_fila:
                fila_encontrada = fila
                logger.info(f"Materia encontrada en fila: {texto_fila}")
                break

        if not fila_encontrada:
            logger.error(f"Materia '{materia_nombre}' no encontrada en inscritas.")
            logger.info("Materias detectadas en las filas:")
            for m in materias_vistas:
                logger.info(f" - Row: {m}")
            return False

        # Si hay un select para "Modo Cambiar" (ej: Ambos), lo seleccionamos
        # Esto suele estar en una columna oculta o específica
        try:
            elemento_cambio = fila_encontrada.find_element(By.NAME, "modocambiar")
            if elemento_cambio.tag_name.lower() == "select":
                select_cambio = Select(elemento_cambio)
                for opt in select_cambio.options:
                    if "AMBOS" in opt.text.upper():
                        select_cambio.select_by_visible_text(opt.text)
                        break
            else:
                logger.info(
                    f"Elemento 'modocambiar' encontrado pero es un <{elemento_cambio.tag_name}>, no se requiere Select."
                )
        except NoSuchElementException:
            pass  # No siempre está presente

        # Click en Cambiar (Buscamos por clase o por icono SVG dentro del botón)
        try:
            # Opción 1: Por clase idBtnCambiar (La más directa según el HTML provisto)
            btn_cambiar = fila_encontrada.find_element(By.CLASS_NAME, "idBtnCambiar")
            driver.execute_script("arguments[0].scrollIntoView(true);", btn_cambiar)
            time.sleep(0.5)
            try:
                btn_cambiar.click()
            except:
                # Si falla el click normal, intentamos por JS
                driver.execute_script("arguments[0].click();", btn_cambiar)
            logger.info("Click en botón cambiar realizado.")

        except NoSuchElementException:
            try:
                # Opción 2: Por selector CSS buscando el botón que contiene el icono de edición
                btn_cambiar = fila_encontrada.find_element(
                    By.CSS_SELECTOR, "button svg[data-icon='edit']"
                )
                # Subir al botón padre
                padre = btn_cambiar.find_element(By.XPATH, "./..")
                driver.execute_script("arguments[0].click();", padre)
                logger.info("Click en botón cambiar realizado (vía icono).")
            except NoSuchElementException:
                logger.error("No se encontró el botón de cambiar grupo.")
                return False

        # Esperar a que cargue el formulario de cambio (nueva página)
        wait.until(EC.presence_of_element_located((By.ID, "idBtnModificar")))

        # 4.5. Seleccionar Modalidad en el formulario de cambio (Normal/Mesa)
        # El select tiene id="idTipo" name="tipo"
        try:
            select_tipo = Select(driver.find_element(By.ID, "idTipo"))
            modalidad_deseada = datos["modalidad"]  # "Normal" o "Mesa"

            # Mapeo: "Normal" -> "N", "Mesa" -> "E" (Mesa de Examen)
            valor_map = "N" if modalidad_deseada == "Normal" else "E"

            # Intentar seleccionar por valor primero
            try:
                select_tipo.select_by_value(valor_map)
                logger.info(
                    f"Modalidad cambiada a: {modalidad_deseada} (Valor: {valor_map})"
                )
                # Al cambiar el tipo, el websis suele recargar los grupos via AJAX o recarga
                time.sleep(1)
            except:
                # Fallback por texto
                for opt in select_tipo.options:
                    if modalidad_deseada.upper() in opt.text.upper():
                        select_tipo.select_by_visible_text(opt.text)
                        time.sleep(1)
                        break

        except NoSuchElementException:
            logger.info(
                "No se encontró selector de modalidad (idTipo). Se mantiene la actual."
            )

        # 5. Seleccionar Grupos (Reusamos la función robusta)
        # Nota: En cambio de grupo, el select de grupo suele tener id="idGrupo" name="grupo"
        return seleccionar_grupos(
            driver, datos["grupo"], datos["practica"], modo="Cambiar"
        )

    except Exception as e:
        logger.error(f"Error en procesar_cambio_grupo: {e}")
        return False


def seleccionar_grupos(driver, grupo, practica, modo="Inscribir"):
    """Selecciona los grupos en los dropdowns finales con búsqueda parcial y reintentos"""
    intentos_seleccion = 0
    max_intentos = 50  # Un número alto para permitir persistencia

    while intentos_seleccion < max_intentos:
        intentos_seleccion += 1
        try:
            wait = WebDriverWait(driver, 5)

            # 1. Verificar si nos botó el sistema (URL de login o error)
            curr_url = driver.current_url.lower()
            if "serv_estudiantes.asp" in curr_url or "login" in curr_url:
                logger.error(
                    "Sesión cerrada o redirigido al login. Se requiere reiniciar Fase 2."
                )
                return False

            # 2. Buscar el selector de grupo
            try:
                select_element = wait.until(
                    EC.presence_of_element_located((By.NAME, "grupo"))
                )
                select_gr = Select(select_element)
            except (TimeoutException, NoSuchElementException):
                logger.warning(
                    f"Selector de grupo no encontrado (Intento {intentos_seleccion}). Recargando página..."
                )
                driver.refresh()
                time.sleep(2)
                continue

            # 3. Lógica de selección flexible para Grupo Teórico
            opcion_encontrada = False
            grupo_str = str(grupo).strip()

            # Intento exacto y parcial
            for opt in select_gr.options:
                texto_opt = opt.text.strip()
                if (
                    texto_opt == grupo_str
                    or texto_opt.startswith(f"{grupo_str} -")
                    or texto_opt.startswith(f"{grupo_str} ")
                ):
                    select_gr.select_by_visible_text(texto_opt)
                    opcion_encontrada = True
                    break

            if not opcion_encontrada:
                logger.warning(
                    f"Grupo '{grupo}' no disponible aún. (Intento {intentos_seleccion}). Recargando..."
                )
                driver.refresh()
                time.sleep(1.5)
                continue

            # 4. Seleccionar Grupo Práctica (si existe)
            if practica:
                practica_str = str(practica).strip()
                try:
                    # Buscamos el segundo select (práctica)
                    selects = driver.find_elements(By.TAG_NAME, "select")
                    select_pr_elem = None
                    for s in selects:
                        if (
                            s.get_attribute("name") == "practica"
                            or s.get_attribute("name") == "grupoPractica"
                        ):
                            select_pr_elem = s
                            break

                    if not select_pr_elem and len(selects) > 1:
                        select_pr_elem = selects[1]  # Fallback al segundo select

                    if select_pr_elem:
                        select_pr = Select(select_pr_elem)
                        encontrado_pr = False
                        for opt in select_pr.options:
                            if (
                                opt.text.strip() == practica_str
                                or opt.text.strip().startswith(f"{practica_str} ")
                            ):
                                select_pr.select_by_visible_text(opt.text)
                                encontrado_pr = True
                                break

                        if not encontrado_pr:
                            logger.warning(
                                f"Práctica '{practica}' no disponible. Recargando..."
                            )
                            driver.refresh()
                            continue
                except Exception as e:
                    logger.warning(f"Error buscando práctica: {e}")

            # 5. Click en el botón final (Inscribir/Modificar)
            try:
                id_btn = "idBtnInscribir" if modo == "Inscribir" else "idBtnModificar"
                btn_final = wait.until(EC.element_to_be_clickable((By.ID, id_btn)))
                btn_final.click()

                # 6. MANEJO DE ALERTAS DE CONFIRMACIÓN (Browser Dialogs)
                time.sleep(0.5)
                try:
                    alert = driver.switch_to.alert
                    logger.info(f"Alerta detectada: {alert.text}. Aceptando...")
                    alert.accept()
                except NoAlertPresentException:
                    pass  # No hay alerta, todo bien

                logger.info(f"Proceso de {modo} finalizado exitosamente.")
                return True

            except Exception as e:
                logger.error(f"Error al hacer click final: {e}")
                return False

        except Exception as e:
            logger.error(f"Error en bucle de selección: {e}")
            time.sleep(2)

    return False
