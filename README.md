# Casino de Oficiales · demostración

Aplicación web para administrar el casino: cantina, rancho al vale, aporcionamiento (cenas y almuerzos), prorratas, facturas, existencias valorizadas por FIFO, lista de precios con IVA, ILA y 5 % de utilidad, comprobantes y relaciones de descuento.

**Esta es una versión de demostración. Todos los nombres, RUT y movimientos son ficticios.**

## Cuentas de prueba (clave 1234)

| Perfil | RUT | Qué puede hacer |
|---|---|---|
| Administrador | 11.111.111-1 | Facturas, existencias, precios, prorratas, usuarios, documentos |
| Oficial | 22.222.222-2 | Registrar su consumo y ver su cuenta |
| Encargado de rancho | 33.333.333-3 | Registrar cenas y almuerzos aporcionados |

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `app.py` | Servidor en Python (Flask). Ingreso con RUT y clave, permisos por rol, base de datos y correos |
| `demo.py` | Usuarios y configuración de la demostración |
| `semilla.json` | Facturas, consumos, prorrata y ración de ejemplo |
| `web/` | La pantalla de la aplicación (página, íconos, facturas XML de ejemplo) |
| `requirements.txt` | Librerías que necesita Python |
| `Iniciar casino.bat` | Abre la aplicación en un PC con Windows |

La base de datos se crea sola la primera vez (`casino.db`) y no se sube a GitHub.

## Probarla en tu PC

1. Instala Python 3.10 o superior desde python.org (marca **Add python.exe to PATH**).
2. Doble clic en **Iniciar casino.bat**. Se abre el navegador en `http://localhost:5000`.

Por consola: `pip install -r requirements.txt` y luego `python app.py --abrir`.
Para volver a los datos iniciales: `python app.py --reiniciar`.

## Publicarla en internet (PythonAnywhere, gratis)

1. Crea una cuenta gratuita en pythonanywhere.com.
2. En **Consoles → Bash** ejecuta:
   ```
   git clone https://github.com/USUARIO/casino-oficiales.git
   pip install --user -r casino-oficiales/requirements.txt
   ```
3. En **Web → Add a new web app → Manual configuration → Python 3.10** (o la más nueva).
4. En el archivo **WSGI configuration file** deja solo esto:
   ```python
   import sys
   sys.path.insert(0, "/home/USUARIO/casino-oficiales")
   from app import app as application
   ```
5. Presiona **Reload**. La aplicación queda en `https://USUARIO.pythonanywhere.com`.

## Tres formas de entrar

1. **Ícono en el PC:** en Chrome o Edge, botón *Crear ícono en el escritorio* (o menú ⋮ → *Instalar página como aplicación*).
2. **Enlace por WhatsApp:** botón *Compartir por WhatsApp* dentro de la aplicación.
3. **Código QR:** afiche impreso con la dirección publicada.

## Pasar de demostración a uso real

- Variable `CASINO_DEMO=0`: desactiva los datos ficticios y el botón *Reiniciar demo*.
- Correos: variables `CASINO_CORREO` (cuenta Gmail) y `CASINO_CLAVE_CORREO` (contraseña de aplicación de Google, no la clave normal).
- Borra `casino.db` y entra: la aplicación pide crear el administrador.
