"""
Casino de Oficiales - servidor en Python (Flask + SQLite)

Qué hace este archivo:
  - Entrega la página de la aplicación (carpeta "web").
  - Guarda todos los datos en una base SQLite (archivo casino.db).
  - Valida el ingreso con RUT y clave, y bloquea tras 5 intentos fallidos.
  - Aplica los permisos según el rol (admin, usuario, rancho).
  - Envía los comprobantes por correo (Gmail) si está configurado.

Cómo se usa en este PC:
  pip install -r requirements.txt
  python app.py            -> abre http://localhost:5000
  python app.py --reiniciar -> vuelve a los datos de demostración
"""
import hashlib
import json
import os
import re
import secrets
import smtplib
import sqlite3
import sys
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, request, send_from_directory

# ---------- configuración ----------
BASE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(BASE, "web")
DB = os.environ.get("CASINO_DB", os.path.join(BASE, "casino.db"))
ZONA = ZoneInfo("America/Santiago")
MINUTOS_SESION = 360        # la sesión dura 6 horas
INTENTOS_MAX = 5            # intentos de clave antes de bloquear
MINUTOS_BLOQUEO = 15
MODO_DEMO = os.environ.get("CASINO_DEMO", "1") == "1"
# Correo: cuenta de Gmail y "contraseña de aplicación" (no la clave normal).
CORREO = os.environ.get("CASINO_CORREO", "")
CLAVE_CORREO = os.environ.get("CASINO_CLAVE_CORREO", "")
CUPO_DIARIO = 100           # máximo de correos por día

RUTA_OK = re.compile(r"^[a-z]+/[A-Za-z0-9_.:@+~\-]{1,200}$")
candado = threading.Lock()
app = Flask(__name__, static_folder=None)


# ---------- base de datos ----------
def conectar():
    c = sqlite3.connect(DB, timeout=20)
    c.row_factory = sqlite3.Row
    return c


def crear_tablas():
    with conectar() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS datos (
            ruta TEXT PRIMARY KEY, coleccion TEXT, id TEXT, json TEXT, actualizado TEXT);
        CREATE INDEX IF NOT EXISTS idx_coleccion ON datos(coleccion);
        CREATE TABLE IF NOT EXISTS sesiones (token TEXT PRIMARY KEY, usuario TEXT, vence REAL);
        CREATE TABLE IF NOT EXISTS intentos (rut TEXT PRIMARY KEY, fallas INTEGER, hasta REAL);
        CREATE TABLE IF NOT EXISTS correos (dia TEXT PRIMARY KEY, enviados INTEGER);
        """)


def filas(c, coleccion=None):
    q = "SELECT ruta, coleccion, id, json FROM datos" + (" WHERE coleccion=?" if coleccion else "")
    out = []
    for r in c.execute(q, (coleccion,) if coleccion else ()):
        try:
            d = json.loads(r["json"] or "{}")
        except ValueError:
            d = {}
        out.append({"ruta": r["ruta"], "col": r["coleccion"], "id": r["id"], "data": d})
    return out


def guardar_fila(c, ruta, data):
    col, id_ = ruta.split("/", 1)
    c.execute("INSERT OR REPLACE INTO datos VALUES (?,?,?,?,?)",
              (ruta, col, id_, json.dumps(data, ensure_ascii=False), datetime.now(ZONA).isoformat(timespec="seconds")))


# ---------- utilidades ----------
def hoy():
    return datetime.now(ZONA).strftime("%Y-%m-%d")


def hash_clave(rut, pin):
    """Misma fórmula que usa la página: SHA-256 de 'casino|RUT|clave'."""
    return hashlib.sha256(f"casino|{rut}|{pin}".encode("utf-8")).hexdigest()


def rut_de(f):
    return f["data"].get("rut") or ("" if f["id"].startswith("ofi-") else f["id"])


def habilitado(u):
    return bool(u) and u.get("activo") is not False and not u.get("eliminado") \
        and not (u.get("hasta") and u["hasta"] < hoy())


def hay_admin(usuarios):
    return any(f["data"].get("rol") == "admin" and f["data"].get("pin") and habilitado(f["data"]) for f in usuarios)


def quien(c, token):
    if not token:
        return None
    r = c.execute("SELECT usuario, vence FROM sesiones WHERE token=?", (token,)).fetchone()
    if not r or r["vence"] < time.time():
        return None
    f = c.execute("SELECT json FROM datos WHERE ruta=?", ("usuarios/" + r["usuario"],)).fetchone()
    if not f:
        return None
    d = json.loads(f["json"])
    if not habilitado(d):
        return None
    return {"id": r["usuario"], "rol": d.get("rol") or "usuario", "email": d.get("email") or ""}


def publico(d):
    """Los datos de usuario nunca salen con la clave: solo '*' si tiene una."""
    o = dict(d)
    o["pin"] = "*" if d.get("pin") else ""
    return o


# ---------- ingreso ----------
def ingresar(rut, pin):
    rut = str(rut or "")
    with candado, conectar() as c:
        r = c.execute("SELECT fallas, hasta FROM intentos WHERE rut=?", (rut,)).fetchone()
        if r and r["hasta"] > time.time() and r["fallas"] >= INTENTOS_MAX:
            return {"ok": False, "msg": f"Demasiados intentos. Espera {MINUTOS_BLOQUEO} minutos."}
        h = hash_clave(rut, str(pin or ""))
        f = next((x for x in filas(c, "usuarios")
                  if rut_de(x) == rut and x["data"].get("pin") == h and habilitado(x["data"])), None)
        if not f:
            fallas = (r["fallas"] if r and r["hasta"] > time.time() else 0) + 1
            c.execute("INSERT OR REPLACE INTO intentos VALUES (?,?,?)", (rut, fallas, time.time() + MINUTOS_BLOQUEO * 60))
            return {"ok": False, "msg": "RUT o clave incorrectos"}
        c.execute("DELETE FROM intentos WHERE rut=?", (rut,))
        c.execute("DELETE FROM sesiones WHERE vence<?", (time.time(),))
        token = secrets.token_urlsafe(32)
        c.execute("INSERT INTO sesiones VALUES (?,?,?)", (token, f["id"], time.time() + MINUTOS_SESION * 60))
        return {"ok": True, "id": f["id"], "rol": f["data"].get("rol") or "usuario", "token": token}


def salir(token):
    with conectar() as c:
        c.execute("DELETE FROM sesiones WHERE token=?", (token or "",))
    return {"ok": True}


# ---------- lectura ----------
def cumple(v, op, valor):
    if op == "==":
        return v == valor
    if op == "array-contains":
        return isinstance(v, list) and valor in v
    if op == "in":
        return isinstance(valor, list) and v in valor
    if op == ">=":
        return v is not None and v >= valor
    if op == "<=":
        return v is not None and v <= valor
    return True


def lote(token, pedidos):
    with conectar() as c:
        u = quien(c, token)
        usuarios = filas(c, "usuarios")
        admin = hay_admin(usuarios)
        res = []
        for p in pedidos or []:
            if p.get("k") == "d":
                ruta = p.get("path", "")
                r = c.execute("SELECT coleccion, json FROM datos WHERE ruta=?", (ruta,)).fetchone()
                if not r or (not u and r["coleccion"] != "config"):
                    res.append(None)
                    continue
                d = json.loads(r["json"])
                res.append(publico(d) if r["coleccion"] == "usuarios" else d)
                continue
            col = p.get("col", "")
            if not u:
                # sin sesión: solo lo necesario para mostrar el ingreso o la configuración inicial
                if col != "usuarios":
                    res.append([])
                elif admin:
                    res.append([{"id": "_admin", "data": {"rol": "admin", "pin": "*", "activo": True, "nombre": "", "grado": ""}}])
                else:
                    res.append([{"id": x["id"], "data": {
                        "grado": x["data"].get("grado", ""), "nombre": x["data"].get("nombre", ""),
                        "rol": x["data"].get("rol") or "usuario", "activo": x["data"].get("activo") is not False,
                        "pin": "*" if x["data"].get("pin") else "", "orden": x["data"].get("orden") or 999}}
                        for x in usuarios])
                continue
            out = []
            for x in (usuarios if col == "usuarios" else filas(c, col)):
                if all(cumple(x["data"].get(w[0]), w[1], w[2]) for w in (p.get("f") or [])):
                    out.append({"id": x["id"], "data": publico(x["data"]) if col == "usuarios" else x["data"]})
            res.append(out)
        return res


# ---------- escritura con permisos ----------
def permitido(u, op, actual, usuarios):
    col, id_ = op["path"].split("/", 1)
    data = op.get("data") or {}
    if col == "usuarios":
        if not hay_admin(usuarios):
            return op["t"] != "delete"              # configuración inicial
        if u and u["rol"] == "admin":
            return True
        return bool(u and id_ == u["id"] and op["t"] == "update" and all(k == "email" for k in data))
    if not u:
        return False
    if u["rol"] == "admin":
        return True
    if col == "consumos":
        return op["t"] == "set" and not actual and data.get("rut") == u["id"] and data.get("por") == u["id"]
    if col == "raciones":
        return u["rol"] == "rancho" and ((op["t"] == "set" and not actual) or
                                         (op["t"] == "update" and actual and actual.get("por") == u["id"]))
    return False


def escribir(token, op):
    if not isinstance(op, dict) or not RUTA_OK.match(str(op.get("path", ""))) or op.get("t") not in ("set", "update", "delete"):
        return {"ok": False, "code": "invalid_argument", "msg": "Ruta no válida"}
    with candado, conectar() as c:
        u = quien(c, token)
        ruta = op["path"]
        r = c.execute("SELECT json FROM datos WHERE ruta=?", (ruta,)).fetchone()
        actual = json.loads(r["json"]) if r else None
        data = dict(op.get("data") or {})
        # la clave nunca se reemplaza por el valor enmascarado que ve la página
        if ruta.startswith("usuarios/") and actual and data.get("pin") == "*":
            data["pin"] = actual.get("pin", "")
        if not permitido(u, op, actual, filas(c, "usuarios")):
            return {"ok": False, "code": "invalid_argument", "msg": "Sin permiso para esta acción"}
        if op["t"] == "delete":
            c.execute("DELETE FROM datos WHERE ruta=?", (ruta,))
            return {"ok": True}
        if op["t"] == "update":
            if actual is None:
                return {"ok": False, "code": "invalid_argument", "msg": "El registro no existe"}
            data = {**actual, **data}
        if ruta.startswith("usuarios/") and actual and op["t"] == "set" and not data.get("pin"):
            data["pin"] = actual.get("pin", "")
        if len(json.dumps(data)) > 400_000:
            return {"ok": False, "code": "invalid_argument", "msg": "Registro demasiado grande"}
        guardar_fila(c, ruta, data)
        return {"ok": True}


# ---------- correo ----------
def enviar_correo(token, para, asunto, texto, html=None):
    with conectar() as c:
        u = quien(c, token)
        if not u:
            return {"ok": False, "msg": "Sesión vencida"}
        lista = [str(e).strip().lower() for e in (para if isinstance(para, list) else [para]) if str(e).strip()]
        registrados = {str(x["data"]["email"]).strip().lower() for x in filas(c, "usuarios") if x["data"].get("email")}
        if not lista or any(e not in registrados for e in lista):
            return {"ok": False, "msg": "El destinatario no es un usuario registrado"}
        if MODO_DEMO or not (CORREO and CLAVE_CORREO):
            # demostración: no se envía nada, la página muestra a quién llegaría
            return {"ok": True, "demo": True, "para": ", ".join(lista)}
        r = c.execute("SELECT enviados FROM correos WHERE dia=?", (hoy(),)).fetchone()
        enviados = r["enviados"] if r else 0
        if enviados + len(lista) > CUPO_DIARIO:
            return {"ok": False, "msg": "Se agotó el cupo diario de correos"}
        m = EmailMessage()
        m["From"] = f"Casino de Oficiales <{CORREO}>"
        m["To"] = ", ".join(lista)
        m["Subject"] = str(asunto or "")[:250]
        m.set_content(texto or "")
        if html:
            m.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
                s.login(CORREO, CLAVE_CORREO)
                s.send_message(m)
        except Exception as e:  # el error se muestra en la página
            return {"ok": False, "msg": "No se pudo enviar el correo: " + str(e)[:150]}
        c.execute("INSERT OR REPLACE INTO correos VALUES (?,?)", (hoy(), enviados + len(lista)))
        return {"ok": True, "quedan": CUPO_DIARIO - enviados - len(lista)}


# ---------- datos de demostración ----------
def cargar_demo():
    import demo
    with candado, conectar() as c:
        c.execute("DELETE FROM datos")
        c.execute("DELETE FROM sesiones")
        c.execute("DELETE FROM intentos")
        mes = datetime.now(ZONA).strftime("%Y-%m")
        for ruta, data in demo.registros(mes):
            guardar_fila(c, ruta, data)


def reiniciar_demo(token):
    if not MODO_DEMO:
        return {"ok": False, "msg": "Solo disponible en la demostración"}
    with conectar() as c:
        u = quien(c, token)
    if not u or u["rol"] != "admin":
        return {"ok": False, "msg": "Solo el administrador puede reiniciar la demostración"}
    cargar_demo()
    return {"ok": True}


# ---------- rutas web ----------
FUNCIONES = {"ingresar": ingresar, "salir": salir, "lote": lote, "escribir": escribir,
             "enviarCorreo": enviar_correo, "reiniciarDemo": reiniciar_demo}


@app.post("/api/<nombre>")
def api(nombre):
    fn = FUNCIONES.get(nombre)
    if not fn:
        return jsonify({"ok": False, "msg": "Función desconocida"}), 404
    cuerpo = request.get_json(silent=True) or {}
    args = cuerpo.get("args") or []
    if not isinstance(args, list):
        return jsonify({"ok": False, "msg": "Petición no válida"}), 400
    try:
        return jsonify(fn(*args))
    except TypeError:
        return jsonify({"ok": False, "msg": "Petición no válida"}), 400


@app.get("/api/estado")
def estado():
    return jsonify({"ok": True, "demo": MODO_DEMO, "correo": bool(CORREO and CLAVE_CORREO) and not MODO_DEMO})


@app.get("/")
def inicio():
    return send_from_directory(WEB, "index.html")


@app.get("/<path:archivo>")
def archivos(archivo):
    return send_from_directory(WEB, archivo)


@app.after_request
def cabeceras(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "same-origin"
    if request.path.startswith("/api/"):
        r.headers["Cache-Control"] = "no-store"
    return r


def preparar():
    crear_tablas()
    with conectar() as c:
        vacio = c.execute("SELECT COUNT(*) FROM datos").fetchone()[0] == 0
    if vacio and MODO_DEMO:
        cargar_demo()


preparar()

if __name__ == "__main__":
    if "--reiniciar" in sys.argv:
        cargar_demo()
        print("Datos de demostración cargados.")
        sys.exit(0)
    puerto = int(os.environ.get("PORT", "5000"))
    print(f"Casino de Oficiales en http://localhost:{puerto}  (Ctrl+C para detener)")
    if "--abrir" in sys.argv:
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://localhost:{puerto}")).start()
    try:
        from waitress import serve
        serve(app, host="0.0.0.0", port=puerto)
    except ImportError:
        app.run(host="0.0.0.0", port=puerto)
