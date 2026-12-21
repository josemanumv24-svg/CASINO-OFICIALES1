"""
Datos de demostración (todos ficticios).

Cuentas de prueba, todas con clave 1234:
  Administrador        RUT 11.111.111-1
  Oficial (usuario)    RUT 22.222.222-2
  Encargado de rancho  RUT 33.333.333-3

Si existe el archivo semilla.json (facturas, consumos y raciones de ejemplo),
también se carga. Sus fechas se mueven al mes actual para que la demo siempre
muestre movimientos del mes en curso.
"""
import hashlib
import json
import os

MES_SEMILLA = "2026-12"   # mes en que se grabaron los movimientos de ejemplo


def _clave(rut, pin="1234"):
    return hashlib.sha256(f"casino|{rut}|{pin}".encode("utf-8")).hexdigest()


CUENTAS = [
    # grado, nombre, RUT, rol, orden
    ("CAP", "Demo Administrador", "11111111-1", "admin", 1),
    ("TTE", "Demo Usuario", "22222222-2", "usuario", 2),
    ("SOF", "Demo Encargado Rancho", "33333333-3", "rancho", 3),
]

OFICIALES = [
    ("CRL", "Andrés Fuentes Rojas", "10234567-3"),
    ("TCL", "Rodrigo Salinas Vera", "12345678-5"),
    ("MAY", "Felipe Contreras Muñoz", "13456789-9"),
    ("CAP", "Ignacio Bravo Pizarro", "14567890-0"),
    ("CAP", "Tomás Herrera Lagos", "15678901-1"),
    ("TTE", "Matías Soto Carrasco", "16789012-1"),
    ("TTE", "Diego Navarro Ríos", "17890123-0"),
    ("STE", "Benjamín Rojas Godoy", "18901234-9"),
    ("STE", "Nicolás Peña Araya", "19012345-6"),
    ("ALF", "Cristóbal Vidal Sepúlveda", "20123456-5"),
]


def registros(mes_actual):
    """Devuelve la lista (ruta, datos) con la que parte la demostración."""
    out = []
    for grado, nombre, rut, rol, orden in CUENTAS:
        out.append((f"usuarios/demo-{rut.split('-')[0]}", {
            "grado": grado, "nombre": nombre, "rol": rol, "activo": True, "orden": orden,
            "rut": rut, "pin": _clave(rut), "email": f"demo{rut[:2]}@ejemplo.cl",
            "creado": f"{mes_actual}-01", "origen": "Demostración"}))
    for i, (grado, nombre, rut) in enumerate(OFICIALES, start=1):
        out.append((f"usuarios/ofi-demo-{i:02d}", {
            "grado": grado, "nombre": nombre, "rol": "usuario", "activo": True, "orden": 10 + i,
            "rut": rut, "pin": "", "creado": f"{mes_actual}-01", "origen": "Demostración (ficticio)"}))
    out.append(("config/general", {"unidad": "Casino de Oficiales", "utilidad": 5, "iva": 19,
                                   "ranchoUtil": False, "correo": True}))
    archivo = os.path.join(os.path.dirname(os.path.abspath(__file__)), "semilla.json")
    if os.path.exists(archivo):
        texto = open(archivo, encoding="utf-8").read().replace(MES_SEMILLA, mes_actual)
        rutas = {r for r, _ in out}
        for ruta, data in json.loads(texto):
            if ruta not in rutas:
                out.append((ruta, data))
    return out
