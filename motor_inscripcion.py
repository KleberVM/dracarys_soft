from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import Select, WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException
from webdriver_manager.chrome import ChromeDriverManager
import requests
import io
import time

def abrir_navegador_umss(datos):
    """
    Inicia Chrome y reintenta el login si el captcha falla.
    Estructura datos: [SIS, Pass, Dia, Mes, Anio]
    """
    chrome_options = Options()
    chrome_options.add_argument("--incognito")
    chrome_options.add_argument("--start-maximized")
    chrome_options.page_load_strategy = 'eager' 
    
    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)
    
    intentos_max = 3
    intento_actual = 0
    logueado = False

    try:
        driver.get("https://websis.umss.edu.bo/serv_estudiantes.asp")
        
        while intento_actual < intentos_max and not logueado:
            intento_actual += 1
            print(f"\n> Intento de Login #{intento_actual}...")

            # 1. Llenar Credenciales (Solo si los campos están vacíos o es el primer intento)
            wait = WebDriverWait(driver, 10)
            sis_input = wait.until(EC.element_to_be_clickable((By.ID, "idCuenta")))
            
            # Limpiar y re-escribir por si acaso
            sis_input.clear()
            sis_input.send_keys(datos[0])
            
            pass_input = driver.find_element(By.ID, "idContrasena")
            pass_input.clear()
            pass_input.send_keys(datos[1])
            
            Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
            Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
            Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])

            # 2. Capturar el Captcha (WebSIS lo cambia en cada fallo)
            captcha_element = wait.until(EC.visibility_of_element_located((By.XPATH, "//img[@alt='imagen']")))
            img_bytes = captcha_element.screenshot_as_png
            
            codigo_ocr = leer_ocr_api(img_bytes)
            print(f"> OCR detectó: {codigo_ocr}")

            # 3. Escribir Captcha y Enviar
            input_captcha = driver.find_element(By.ID, "idCodigo")
            input_captcha.clear()
            input_captcha.send_keys(codigo_ocr)
            
            driver.find_element(By.ID, "idBtnSubmit").click()
            
            # 4. VERIFICACIÓN DE ÉXITO O ERROR
            time.sleep(2) # Esperar a que la página reaccione
            
            # Buscamos si aparece el mensaje de error de tu imagen
            errores = driver.find_elements(By.XPATH, "//*[contains(text(), 'incorrecto')]")
            
            if len(errores) > 0:
                print("> Error detectado: Captcha incorrecto. Reintentando...")
                # El bucle continúa
            else:
                # Si no hay errores, asumimos que entramos (o cambió la URL)
                print("> Login exitoso o avanzando de página...")
                logueado = True

        if not logueado:
            print(f"!!! Se agotaron los {intentos_max} intentos. Revisa tu contraseña o el OCR.")

    except Exception as e:
        print(f"Error crítico en motor: {e}")
    
    return driver

def leer_ocr_api(img_bytes):
    try:
        url = "https://api.easyocr.org/ocr"
        files = {"file": ("captcha.png", io.BytesIO(img_bytes), "image/png")}
        resp = requests.post(url, files=files, timeout=10)
        data = resp.json()
        
        if 'words' in data and len(data['words']) > 0:
            return data['words'][0].get('text', '').strip().upper()
        return "FAIL"
    except:
        return "ERROR_CONEXION"
    
def iniciar_fase1_manual(datos):
    """Abre el navegador y llena SIS, Pass y Fecha inmediatamente"""
    options = Options()
    options.add_argument("--incognito")
    options.page_load_strategy = 'eager' # RAPIDEZ MÁXIMA: No espera CSS/Imágenes
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    driver.get("https://websis.umss.edu.bo/serv_estudiantes.asp")
    
    # Llenado veloz (sin esperar a que cargue toda la página)
    driver.find_element(By.ID, "idCuenta").send_keys(datos[0])
    driver.find_element(By.ID, "idContrasena").send_keys(datos[1])
    Select(driver.find_element(By.ID, "idDia")).select_by_value(datos[2])
    Select(driver.find_element(By.ID, "idMes")).select_by_value(datos[3])
    Select(driver.find_element(By.ID, "idAnio")).select_by_value(datos[4])
    
    # El foco se pone en el captcha para que el usuario escriba rápido
    driver.find_element(By.ID, "idCodigo").click()
    return driver

def iniciar_fase2_login(driver):
    """Solo hace clic en el botón de ingresar"""
    driver.find_element(By.ID, "idBtnSubmit").click()
    # Aquí continuará la lógica de buscar la materia...

def iniciar_con_ocr(datos):
    """Login completo con OCR esperando que la imagen cargue"""
    options = Options()
    options.add_argument("--incognito")
    options.page_load_strategy = 'normal' # Esperamos imagen para el OCR
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    driver.get("https://websis.umss.edu.bo/serv_estudiantes.asp")
    
    # ... (Aquí va tu lógica de leer_ocr_api y llenar todo)
    # Al final hace clic en ingresar automáticamente
    return driver


def realizar_inscripcion_materia(driver, datos, codigos):
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import Select, WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException, NoAlertPresentException, UnexpectedAlertPresentException
    import time

    # Configuración de tiempos como en tu Java
    wait10 = WebDriverWait(driver, 10)
    wait3 = WebDriverWait(driver, 5) # Reducido un poco para agilidad, pero seguro
    
    # URLs Oficiales
    URL_CODIGOS = "https://websis.umss.edu.bo/stud_loginInscripcion.asp?codser=STUD&idcat=39"
    URL_OFERTA = "https://websis.umss.edu.bo/stud_AnadirMaterias.asp?servicio=s&codSer=STUD&idCat=39"
    URL_INSCRITAS = "https://websis.umss.edu.bo/stud_inscripcion.asp?codSer=STUD&idCat=39"

    print(f"\n>>> PROCESANDO: {datos['nombre']} ({datos['modo']})")

    # =========================================================================
    # BLOQUE 0: INICIO Y NAVEGACIÓN A CÓDIGOS
    # =========================================================================
    try:
        # Intentamos ir directo a la validación de códigos o detectar si ya estamos dentro
        if "loginInscripcion" not in driver.current_url and "AnadirMaterias" not in driver.current_url:
            print("> Navegando desde Menú Principal...")
            try:
                enlace = wait3.until(EC.element_to_be_clickable((By.XPATH, "//a[contains(., 'Inscribirse via Internet')]")))
                enlace.click()
            except:
                driver.get(URL_CODIGOS)
    except:
        pass

    # =========================================================================
    # BLOQUE COD: VALIDACIÓN DE CÓDIGOS (C1 - C5)
    # =========================================================================
    # Solo ejecutamos si estamos en la pantalla de códigos
    if "loginInscripcion" in driver.current_url:
        print("> Validando Códigos de Seguridad...")
        bloque_cod = False
        for _ in range(3): # 3 Intentos como en Java
            try:
                # Detectamos los labels verdes (Ej: "1:", "4:")
                lbl1 = wait3.until(EC.presence_of_element_located((By.XPATH, "//form[@id='idFrmLogin']//tr[1]/td[1]//span"))).text
                lbl2 = wait3.until(EC.presence_of_element_located((By.XPATH, "//form[@id='idFrmLogin']//tr[2]/td[1]//span"))).text
                
                idx1 = int(lbl1.replace(":", "").strip()) - 1
                idx2 = int(lbl2.replace(":", "").strip()) - 1
                
                # Llenamos
                driver.find_element(By.ID, "idInput1").send_keys(codigos[idx1])
                driver.find_element(By.ID, "idInput2").send_keys(codigos[idx2])
                
                # Click Ingresar
                driver.find_element(By.ID, "idBtnSubmit").click()
                bloque_cod = True
                break
            except Exception as e:
                print(f"Retrying Codes: {e}")
                driver.get(URL_CODIGOS)
        
        if not bloque_cod: return False, "Fallo al ingresar códigos."

        # Esperar botón 'Añadir Materia' para confirmar acceso
        try:
            wait3.until(EC.presence_of_element_located((By.ID, "idBtnAnadir")))
        except:
            return False, "Códigos incorrectos o sistema lento."

    # =========================================================================
    # BLOQUE LÓGICO: INSCRIBIR vs CAMBIAR
    # =========================================================================
    
    # -------------------------------------------------------------------------
    # CASO 1: MODO INSCRIBIR
    # -------------------------------------------------------------------------
    if datos['modo'] == "Inscribir":
        print("> Verificando si ya existe en inscritas...")
        # 1. Verificar si ya está inscrita (Bloque 1 de Java)
        for _ in range(3):
            try:
                driver.get(URL_INSCRITAS)
                tabla = wait3.until(EC.presence_of_element_located((By.XPATH, "//form//table")))
                if datos['nombre'].upper() in tabla.text.upper():
                    return False, f"Ya estás inscrito en {datos['nombre']}. Usa 'Cambiar'."
                break
            except: continue
        
        # 2. Ir a la Oferta (Bloque M de Java)
        print("> Entrando a Oferta de Materias...")
        en_oferta = False
        for _ in range(3):
            try:
                driver.get(URL_OFERTA)
                wait3.until(EC.presence_of_element_located((By.XPATH, "/html/body/div[5]/div[2]/table")))
                en_oferta = True
                break
            except: continue
        
        if not en_oferta: return False, "No se pudo cargar la tabla de oferta."

        # 3. Buscar Materia y Seleccionar Modalidad (Bloque 3 de Java)
        try:
            filas = driver.find_elements(By.TAG_NAME, "tr")
            target = None
            for f in filas:
                if datos['nombre'].upper() in f.text.upper():
                    target = f
                    break
            
            if not target: return False, "Materia no habilitada en oferta."

            # Modalidad Mesa/Normal
            if "Mesa" in datos['asistencia']:
                try:
                    sel = Select(target.find_element(By.NAME, "attend"))
                    found_mesa = False
                    for op in sel.options:
                        if "ME" in op.text.upper():
                            sel.select_by_visible_text(op.text)
                            found_mesa = True
                            break
                    if not found_mesa: return False, "No hay cupo Mesa."
                except: return False, "Error al seleccionar Mesa."

            # Click en el botón de la fila
            target.find_element(By.TAG_NAME, "button").click()
        
        except Exception as e:
            return False, f"Error seleccionando materia: {str(e)}"

    # -------------------------------------------------------------------------
    # CASO 2: MODO CAMBIAR
    # -------------------------------------------------------------------------
    else: # Modo Cambiar
        print("> Buscando materia para Cambiar de Grupo...")
        encontrada_para_cambio = False
        for _ in range(3):
            try:
                driver.get(URL_INSCRITAS)
                tabla = wait3.until(EC.presence_of_element_located((By.XPATH, "//form//table")))
                filas = tabla.find_elements(By.TAG_NAME, "tr")
                
                target = None
                for f in filas:
                    if datos['nombre'].upper() in f.text.upper():
                        target = f
                        break
                
                if not target: return False, "No estás inscrito en esta materia."

                # Intentar seleccionar "Ambos" si existe el combo (Lógica Java)
                try:
                    sel_c = Select(target.find_element(By.NAME, "modocambiar"))
                    for op in sel_c.options:
                        if "AMBOS" in op.text.upper():
                            sel_c.select_by_visible_text(op.text)
                            break
                except: pass

                # Click en Cambiar
                btn = target.find_element(By.CLASS_NAME, "idBtnCambiar")
                driver.execute_script("arguments[0].click();", btn)
                encontrada_para_cambio = True
                break
            except: continue
        
        if not encontrada_para_cambio: return False, "Fallo al intentar cambiar grupo."

    # =========================================================================
    # BLOQUE COMÚN: SELECCIÓN DE GRUPOS Y CONFIRMACIÓN
    # =========================================================================
    print("> Seleccionando Grupos...")
    try:
        # Esperar a que cargue la ventana/modal de grupos
        sel_gr_elem = wait3.until(EC.presence_of_element_located((By.NAME, "grupo")))
        sel_gr = Select(sel_gr_elem)
        
        # Buscar Grupo Teórico (Lógica fuzzy del Java)
        g_found = False
        grupo_buscado = datos['grupo'].upper().strip()
        
        for op in sel_gr.options:
            txt = op.text.upper().strip()
            # Criterios de coincidencia del Java
            if txt == grupo_buscado: # Coincidencia exacta
                sel_gr.select_by_visible_text(op.text)
                g_found = True; break
            if txt.startswith(f"{grupo_buscado} -"): # "1 - NOMBRE"
                sel_gr.select_by_visible_text(op.text)
                g_found = True; break
            if len(grupo_buscado) > 4 and grupo_buscado in txt: # Nombre largo
                sel_gr.select_by_visible_text(op.text)
                g_found = True; break
        
        if not g_found: return False, f"Grupo {grupo_buscado} no existe/lleno."

        # Buscar Grupo Práctico
        try:
            # Espera corta para ver si existe Práctica
            sel_pr_elem = WebDriverWait(driver, 2).until(EC.presence_of_element_located((By.NAME, "grupoPractica")))
            
            if not datos['practica'] or datos['practica'].strip() == "":
                return False, "ERROR: Materia exige grupo PRÁCTICO."
            
            sel_pr = Select(sel_pr_elem)
            p_found = False
            prac_buscada = datos['practica'].upper().strip()
            
            for op in sel_pr.options:
                if op.text.upper().strip().startswith(prac_buscada):
                    sel_pr.select_by_visible_text(op.text)
                    p_found = True
                    break
            
            if not p_found: return False, f"Práctica {prac_buscada} no existe."
            
        except TimeoutException:
            print("INFO: Materia sin práctica.")

        # CLIC FINAL (Diferente ID según modo)
        btn_id = "idBtnModificar" if datos['modo'] == "Cambiar" else "idBtnAnadir"
        driver.find_element(By.ID, btn_id).click()
        
        # Manejo de Alertas Post-Click (Java Style)
        try:
            WebDriverWait(driver, 3).until(EC.alert_is_present())
            alerta = driver.switch_to.alert
            txt_alerta = alerta.text.lower()
            alerta.accept()
            if "practica" in txt_alerta:
                return False, "WebSIS rechazó: Falta Grupo Práctico."
        except: pass

        # =========================================================================
        # BLOQUE V: VERIFICACIÓN FINAL
        # =========================================================================
        print("> Verificando inscripción...")
        inscripcion_exitosa = False
        for _ in range(3):
            try:
                driver.get(URL_INSCRITAS)
                tabla = wait3.until(EC.presence_of_element_located((By.XPATH, "//form//table")))
                if datos['nombre'].upper() in tabla.text.upper():
                    # Si es cambiar, verificar que el grupo sea el nuevo
                    if datos['modo'] == "Cambiar":
                        filas = tabla.find_elements(By.TAG_NAME, "tr")
                        for f in filas:
                            if datos['nombre'].upper() in f.text.upper():
                                if datos['grupo'].upper() in f.text.upper():
                                    inscripcion_exitosa = True
                    else:
                        inscripcion_exitosa = True
                break
            except: continue

        if inscripcion_exitosa:
            return True, "PROCESO EXITOSO"
        else:
            return False, "No se verificó la inscripción en la tabla final."

    except Exception as e:
        return False, f"Error crítico: {str(e)}"
    
