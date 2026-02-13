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