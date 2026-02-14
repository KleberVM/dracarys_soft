from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException, NoAlertPresentException
from webdriver_manager.chrome import ChromeDriverManager
import requests
import io
import time
import logging
import threading

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("motor_inscripcion.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

URL_WEBSIS = "https://websis.umss.edu.bo/serv_estudiantes.asp"
URL_OFERTA = "https://websis.umss.edu.bo/stud_AnadirMaterias.asp?servicio=s&codSer=STUD&idCat=39"
URL_INSCRITAS = "https://websis.umss.edu.bo/stud_inscripcion.asp?codSer=STUD&idCat=39"
URL_CODIGOS = "https://websis.umss.edu.bo/stud_loginInscripcion.asp?codser=STUD&idcat=39"

def abrir_navegador_umss(datos):
    """Login automático completo con OCR y reintentos infinitos ante errores de servidor"""
    intentos_max = 50 
    options = Options()
    options.add_argument("--incognito")
    options.page_load_strategy = 'eager'
    
    while True: # Bucle infinito de reinicio de navegador ante errores críticos
        try:
            driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
            driver.get(URL_WEBSIS)
            
            logueado = False
            intento_actual = 0
            
            while intento_actual < intentos_max and not logueado:
                # Verificar error de servidor inmediatamente
                if "error occurred on the server" in driver.page_source.lower():
                    logger.error("Error de servidor detectado en login. Reiniciando navegador...")
                    driver.quit()
                    break # Sale al bucle de reintento de navegador

                intento_actual += 1
                logger.info(f"Intento de Login OCR #{intento_actual}...")

                try:
                    wait = WebDriverWait(driver, 10)
                    sis_input = wait.until(EC.element_to_be_clickable((By.ID, "idCuenta")))
                    
                    sis_input.clear()
                    sis_input.send_keys(datos[0])
                    
                    pass_input = driver.find_element(By.ID, "idContrasena")
                    pass_input.clear()
                    pass_input.send_keys(datos[1])
                    
                    Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
                    Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
                    Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])

                    captcha_element = wait.until(EC.visibility_of_element_located((By.XPATH, "//img[@alt='imagen']")))
                    img_bytes = captcha_element.screenshot_as_png
                    
                    codigo_ocr = leer_ocr_api(img_bytes)
                    logger.info(f"OCR detectó: {codigo_ocr}")

                    input_captcha = driver.find_element(By.ID, "idCodigo")
                    input_captcha.clear()
                    input_captcha.send_keys(codigo_ocr)
                    
                    driver.find_element(By.ID, "idBtnSubmit").click()
                    
                    time.sleep(2)
                    
                    # Verificar si seguimos en login
                    if "serv_estudiantes.asp" not in driver.current_url.lower():
                        logger.info("Login exitoso (cambio de URL).")
                        logueado = True
                        return driver # Éxito total
                    
                    errores = driver.find_elements(By.XPATH, "//*[contains(text(), 'incorrecto')]")
                    if len(errores) > 0:
                        logger.warning("Captcha incorrecto. Reintentando...")
                    else:
                        # Si no hay mensaje de error pero seguimos en login, quizás fue saturación
                        logger.warning("Seguimos en login sin error aparente. Reintentando...")
                        driver.refresh()
                
                except Exception as e:
                    logger.warning(f"Error durante intento de login: {e}")
                    driver.refresh()
                    time.sleep(1)

        except Exception as e:
            logger.error(f"Error crítico en navegador OCR: {e}. Reintentando en 5s...")
            try: driver.quit()
            except: pass
            time.sleep(5)

def leer_ocr_api(img_bytes):
    try:
        url = "https://api.easyocr.org/ocr"
        files = {"file": ("captcha.png", io.BytesIO(img_bytes), "image/png")}
        resp = requests.post(url, files=files, timeout=10)
        data = resp.json()
        
        if 'words' in data and len(data['words']) > 0:
            return data['words'][0].get('text', '').strip().upper()
        return "FAIL"
    except Exception as e:
        logger.error(f"Error en OCR API: {e}")
        return "ERROR_CONEXION"

def iniciar_fase1_manual(datos):
    """Fase 1: Abre navegador y llena datos básicos"""
    options = Options()
    options.add_argument("--incognito")
    options.page_load_strategy = 'eager'
    
    try:
        driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
        driver.get(URL_WEBSIS)
        
        wait = WebDriverWait(driver, 10)
        wait.until(EC.presence_of_element_located((By.ID, "idCuenta"))).send_keys(datos[0])
        driver.find_element(By.ID, "idContrasena").send_keys(datos[1])
        Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
        Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
        Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])
        
        driver.find_element(By.ID, "idCodigo").click()
        return driver
    except Exception as e:
        logger.error(f"Error en Fase 1: {e}")
        raise e

def rellenar_login_y_esperar(driver, datos):
    """Detecta si estamos en login o error crítico, rellena y avisa para que el usuario ponga el captcha"""
    try:
        curr_url = driver.current_url.lower()
        page_source = driver.page_source.lower()
        
        # 1. Detectar error de servidor "An error occurred on the server"
        if "error occurred on the server" in page_source or "contact the system administrator" in page_source:
            logger.error("Error crítico del servidor detectado. Reiniciando navegador...")
            return "REINICIAR"

        # 2. Detectar si estamos en la página de login principal
        if "serv_estudiantes.asp" in curr_url:
            logger.info("Detectada página de login. Rellenando datos básicos...")
            wait = WebDriverWait(driver, 5)
            
            # Esperar a que los campos estén disponibles
            sis_input = wait.until(EC.element_to_be_clickable((By.ID, "idCuenta")))
            sis_input.clear()
            sis_input.send_keys(datos["sis"])
            
            pass_input = driver.find_element(By.ID, "idContrasena")
            pass_input.clear()
            pass_input.send_keys(datos["password"])
            
            # Rellenar fecha de nacimiento
            Select(driver.find_element(By.ID, "idDia")).select_by_value(datos["dia"])
            Select(driver.find_element(By.ID, "idMes")).select_by_value(datos["mes"])
            Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos["anio"])
            
            logger.info("Datos de login rellenados. Esperando captcha del usuario y clic en Fase 2.")
            return "LOGIN_RELLENADO"
            
        return "OK"
    except Exception as e:
        logger.error(f"Error en rellenar_login_y_esperar: {e}")
        return "ERROR"

def iniciar_fase2_inscripcion(driver, datos_materia, codigos_inscripcion):
    """
    Fase 2 completa: Login final -> Manejo de Códigos -> Inscripción de Materia
    Incluye bucle de reintento para esperar la apertura del sistema.
    """
    try:
        logger.info(f"Iniciando Fase 2 para: {datos_materia['materia']}")
        
        # 1. Verificar si estamos en la pantalla de login y hacer click si es necesario
        try:
            if "serv_estudiantes.asp" in driver.current_url:
                btn_login = driver.find_element(By.ID, "idBtnSubmit")
                if btn_login.is_enabled():
                    btn_login.click()
                    logger.info("Click en 'Ingresar' realizado.")
                    time.sleep(1) # Dar tiempo al navegador para enviar el POST
        except Exception:
            pass # Puede que el usuario ya haya hecho click o cambiado de página

        apertura = False
        intentos_apertura = 0
        max_intentos_apertura = 20 # Aumentamos intentos pero con esperas inteligentes

        while not apertura and intentos_apertura < max_intentos_apertura:
            intentos_apertura += 1
            try:
                # Verificar estado del driver antes de operar
                if not driver.service.is_connectable():
                    logger.error("El navegador parece estar cerrado.")
                    return False

                current_url = driver.current_url
                logger.info(f"Estado Fase 2 (Intento {intentos_apertura}): {current_url}")

                # CASO 1: Seguimos en Login
                if "serv_estudiantes.asp" in current_url:
                    # Rellenar automáticamente si estamos aquí
                    status_login = rellenar_login_y_esperar(driver, {
                        "sis": datos_materia.get("sis", ""),
                        "password": datos_materia.get("password", ""),
                        "dia": datos_materia.get("dia", ""),
                        "mes": datos_materia.get("mes", ""),
                        "anio": datos_materia.get("anio", "")
                    })
                    if status_login == "LOGIN_RELLENADO":
                        return "REINICIAR_FASE2"
                    
                    # Verificar si hay mensaje de error (captcha incorrecto)
                    if "incorrecto" in driver.page_source.lower():
                        logger.error("Captcha incorrecto detectado. Abortando Fase 2.")
                        return False
                    
                    # Si llevamos varios intentos en login sin cambio, forzamos ir a códigos
                    if intentos_apertura > 5:
                        logger.warning("Login estancado. Intentando forzar navegación a Códigos...")
                        driver.get(URL_CODIGOS)
                    else:
                        # Esperar pasivamente a que el servidor responda
                        time.sleep(2)

                # CASO 2: Pantalla de Códigos (Captcha de texto)
                elif "loginInscripcion" in current_url:
                    logger.info("Pantalla de códigos detectada. Intentando resolver...")
                    if manejar_codigos_inscripcion(driver, codigos_inscripcion):
                        # Si los códigos se enviaron bien, esperar redirección
                        time.sleep(1)
                    else:
                        # Si falló (ej: no encontró inputs), esperar y reintentar
                        time.sleep(2)

                # CASO 3: Estamos en Oferta o Inscritas (pero quizás no se ve el botón aún)
                elif "AnadirMaterias" in current_url or "inscripcion" in current_url:
                    # Verificar salud de la conexión antes de proceder
                    try:
                        driver.current_url
                    except Exception as e:
                        logger.error(f"Conexión perdida en Oferta/Inscritas: {e}")
                        return "ERROR_CONEXION"

                    # Si estamos aquí pero algo falló antes, intentamos recargar para limpiar errores de JS o saturación
                    if intentos_apertura % 5 == 0:
                        logger.info("Recarga preventiva para asegurar sincronización...")
                        driver.refresh()
                        time.sleep(2)

                    if datos_materia["modo"] == "Inscribir":
                        exito = procesar_inscripcion_materia(driver, datos_materia)
                    else:
                        exito = procesar_cambio_grupo(driver, datos_materia)
                    
                    if exito == "REINICIAR_FASE2":
                        return "REINICIAR_FASE2"
                    if exito == "ERROR_CONEXION":
                        return "ERROR_CONEXION"
                    return exito

                # CASO 5: Error del Servidor o Mensaje Crítico
                elif "error occurred on the server" in driver.page_source.lower() or "contact the system administrator" in driver.page_source.lower():
                    logger.error("Error crítico del servidor detectado. Reiniciando navegador...")
                    driver.quit()
                    return "REINICIAR_NAV"
                
                else:
                    # Detectar otros estados de login o URL desconocida
                    status_login = rellenar_login_y_esperar(driver, {
                        "sis": datos_materia.get("sis", ""),
                        "password": datos_materia.get("password", ""),
                        "dia": datos_materia.get("dia", ""),
                        "mes": datos_materia.get("mes", ""),
                        "anio": datos_materia.get("anio", "")
                    })
                    
                    if status_login == "LOGIN_RELLENADO":
                        # El usuario debe poner el captcha y volver a darle a Fase 2
                        return "REINICIAR_FASE2"

                    logger.warning("URL desconocida. Reintentando navegación a Códigos...")
                    driver.get(URL_CODIGOS)
                    time.sleep(2)

            except (WebDriverException, ConnectionError) as e:
                msg = str(e).lower()
                if "invalid session" in msg or "closed" in msg or "connection refused" in msg:
                    logger.error("Conexión con el navegador perdida. Deteniendo proceso.")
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
            label1_elem = input1.find_element(By.XPATH, "./../preceding-sibling::td//span")
            label2_elem = input2.find_element(By.XPATH, "./../preceding-sibling::td//span")
            
            label1_text = label1_elem.text.strip().replace(":", "")
            label2_text = label2_elem.text.strip().replace(":", "")
            
        except Exception:
            # Fallback a XPath absoluto si la estructura relativa falla (aunque es raro)
            logger.warning("Fallo detección relativa de etiquetas. Intentando absoluta...")
            label1_text = driver.find_element(By.XPATH, "/html/body/div[5]/div/div[1]/table/tbody/tr/td/form/table/tbody/tr[1]/td[1]/span").text.strip().replace(":", "")
            label2_text = driver.find_element(By.XPATH, "/html/body/div[5]/div/div[1]/table/tbody/tr/td/form/table/tbody/tr[2]/td[1]/span").text.strip().replace(":", "")

        if not label1_text.isdigit() or not label2_text.isdigit():
            logger.error(f"Etiquetas de código no numéricas: '{label1_text}', '{label2_text}'")
            return False

        idx1 = int(label1_text) - 1
        idx2 = int(label2_text) - 1
        
        logger.info(f"Pide códigos {idx1+1} y {idx2+1}. Enviando...")
        
        driver.find_element(By.ID, "idInput1").send_keys(codigos[idx1])
        driver.find_element(By.ID, "idInput2").send_keys(codigos[idx2])
        
        driver.find_element(By.ID, "idBtnSubmit").click()
        return True
    except Exception as e:
        logger.error(f"Error en manejar_codigos_inscripcion: {e}")
        return False

def procesar_inscripcion_materia(driver, datos):
    """Busca la materia en oferta e inscribe"""
    try:
        driver.get(URL_OFERTA)
        wait = WebDriverWait(driver, 10)
        
        # Buscar la fila de la materia
        materia_nombre = datos["materia"].upper()
        tabla = wait.until(EC.presence_of_element_located((By.XPATH, "/html/body/div[5]/div[2]/table")))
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

def procesar_cambio_grupo(driver, datos):
    """Busca la materia inscrita y cambia el grupo"""
    try:
        if "inscripcion" not in driver.current_url:
            driver.get(URL_INSCRITAS)
            
        wait = WebDriverWait(driver, 10)
        
        materia_nombre = datos["materia"].strip().upper()
        logger.info(f"Buscando materia inscrita para cambio: {materia_nombre}")
        
        # Websis usa tablas con clases específicas a veces
        # Estrategia robusta: Buscar todas las filas y limpiar espacios
        # Intentamos ser más específicos con la tabla si es posible
        try:
            # Buscamos la tabla que contiene el encabezado de "Materia" o similar
            tabla = wait.until(EC.presence_of_element_located((By.XPATH, "//table[.//th[contains(text(), 'Materia')] or .//td[contains(text(), 'Materia')]]")))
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
            if not texto_raw: continue
            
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
                logger.info(f"Elemento 'modocambiar' encontrado pero es un <{elemento_cambio.tag_name}>, no se requiere Select.")
        except NoSuchElementException:
            pass # No siempre está presente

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
                btn_cambiar = fila_encontrada.find_element(By.CSS_SELECTOR, "button svg[data-icon='edit']")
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
            modalidad_deseada = datos["modalidad"] # "Normal" o "Mesa"
            
            # Mapeo: "Normal" -> "N", "Mesa" -> "E" (Mesa de Examen)
            valor_map = "N" if modalidad_deseada == "Normal" else "E"
            
            # Intentar seleccionar por valor primero
            try:
                select_tipo.select_by_value(valor_map)
                logger.info(f"Modalidad cambiada a: {modalidad_deseada} (Valor: {valor_map})")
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
            logger.info("No se encontró selector de modalidad (idTipo). Se mantiene la actual.")

        # 5. Seleccionar Grupos (Reusamos la función robusta)
        # Nota: En cambio de grupo, el select de grupo suele tener id="idGrupo" name="grupo"
        return seleccionar_grupos(driver, datos["grupo"], datos["practica"], modo="Cambiar")

    except Exception as e:
        logger.error(f"Error en procesar_cambio_grupo: {e}")
        return False

def seleccionar_grupos(driver, grupo, practica, modo="Inscribir"):
    """Selecciona los grupos en los dropdowns finales con búsqueda parcial y reintentos"""
    intentos_seleccion = 0
    max_intentos = 100 # Aumentamos el límite de intentos para mayor persistencia
    
    while intentos_seleccion < max_intentos:
        intentos_seleccion += 1
        try:
            # Verificación de conexión básica antes de empezar el intento
            try:
                driver.current_url
            except Exception as e:
                logger.error(f"Error de conexión con el navegador: {e}")
                return "ERROR_CONEXION"

            wait = WebDriverWait(driver, 5)
            
            # 1. Verificar si nos botó el sistema (URL de login o error)
            curr_url = driver.current_url.lower()
            if "serv_estudiantes.asp" in curr_url or "login" in curr_url:
                logger.error("Sesión cerrada o redirigido al login. Se requiere reiniciar Fase 2.")
                return "REINICIAR_FASE2"
            
            # 2. Buscar el selector de grupo
            try:
                select_element = wait.until(EC.presence_of_element_located((By.NAME, "grupo")))
                select_gr = Select(select_element)
            except (TimeoutException, NoSuchElementException):
                logger.warning(f"Selector de grupo no encontrado (Intento {intentos_seleccion}). Recargando página...")
                driver.refresh()
                time.sleep(2)
                continue

            # 3. Lógica de selección flexible para Grupo Teórico
            opcion_encontrada = False
            grupo_str = str(grupo).strip()
            
            # Intento exacto y parcial
            logger.info(f"Buscando grupo '{grupo_str}' en las opciones disponibles...")
            opciones_texto = [opt.text.strip() for opt in select_gr.options]
            logger.info(f"Opciones encontradas: {opciones_texto}")

            for opt in select_gr.options:
                texto_opt = opt.text.strip()
                # Coincidencia exacta o empieza con "X -" o "X "
                if texto_opt == grupo_str or texto_opt.startswith(f"{grupo_str} -") or texto_opt.startswith(f"{grupo_str} "):
                    logger.info(f"Grupo coincidente encontrado: '{texto_opt}'. Seleccionando...")
                    select_gr.select_by_visible_text(texto_opt)
                    opcion_encontrada = True
                    break
            
            if not opcion_encontrada:
                logger.warning(f"Grupo '{grupo}' no disponible aún. (Intento {intentos_seleccion}). Recargando...")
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
                        if s.get_attribute("name") == "practica" or s.get_attribute("name") == "grupoPractica":
                            select_pr_elem = s
                            break
                    
                    if not select_pr_elem and len(selects) > 1:
                        select_pr_elem = selects[1] # Fallback al segundo select

                    if select_pr_elem:
                        select_pr = Select(select_pr_elem)
                        encontrado_pr = False
                        for opt in select_pr.options:
                            if opt.text.strip() == practica_str or opt.text.strip().startswith(f"{practica_str} "):
                                select_pr.select_by_visible_text(opt.text)
                                encontrado_pr = True
                                break
                        
                        if not encontrado_pr:
                            logger.warning(f"Práctica '{practica}' no disponible. Recargando...")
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
                    pass # No hay alerta, todo bien
                
                logger.info(f"Proceso de {modo} finalizado exitosamente.")
                return True

            except Exception as e:
                logger.error(f"Error al hacer click final: {e}")
                # Si falló el clic pero seguimos en la página, recargamos
                driver.refresh()
                continue

        except Exception as e:
            msg = str(e).lower()
            if "connection" in msg or "10061" in msg or "invalid session" in msg:
                logger.error(f"Error crítico de conexión: {e}")
                return "ERROR_CONEXION"
            
            logger.error(f"Error en bucle de selección: {e}")
            time.sleep(2)
            driver.refresh()
            
    return False
