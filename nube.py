"""Inicio de sesión con Google y sincronización por Google Drive. | Google sign-in and Google Drive sync.

Solo usa la carpeta privada de la app (appDataFolder): no puede ver tus otros archivos.
It only uses the app's private folder (appDataFolder): it cannot see your other files.
"""
import base64
import hashlib
import http.server
import json
import os
import secrets
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

PERMISO = "https://www.googleapis.com/auth/drive.appdata"
ARCHIVO = "mi-organizador.json"
DRIVE = "https://www.googleapis.com/drive/v3/files"
SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
contexto = ssl.create_default_context  # el programa principal pone uno mejor | the main app provides a better one


class SinSesion(Exception):
    """Google ya no acepta la sesión. | Google no longer accepts the session."""


class SinPermiso(Exception):
    pass


class Cancelado(Exception):
    pass


def cliente():
    """Datos de TU proyecto de Google (archivo google_cliente.json). | Your Google project client file."""
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        ruta = os.path.join(base, "google_cliente.json") if base else ""
        if ruta and os.path.exists(ruta):
            try:
                with open(ruta, encoding="utf-8") as f:
                    return json.load(f)["installed"]  # tipo "Aplicación de escritorio" | "Desktop app" type
            except Exception:
                return None
    return None


def _pedir(url, datos=None, cabeceras=None, metodo=None):
    req = urllib.request.Request(url, data=datos, headers=cabeceras or {}, method=metodo)
    with urllib.request.urlopen(req, timeout=20, context=contexto()) as r:
        return r.read(64 * 2**20)


def _token(campos):
    c = cliente()
    campos = {**campos, "client_id": c["client_id"], "client_secret": c["client_secret"]}
    return json.loads(_pedir("https://oauth2.googleapis.com/token", urllib.parse.urlencode(campos).encode()))


def iniciar_sesion(cancelado, abrir=webbrowser.open, espera=180):
    """Abre el navegador y espera la respuesta en esta misma PC (OAuth con PKCE).
    Opens the browser and waits for the answer on this computer."""
    verificador, estado = secrets.token_urlsafe(64), secrets.token_urlsafe(24)
    reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    respuesta = {}

    class Recibir(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if q.get("state") == estado:  # solo nuestra petición | only our own request
                respuesta.update(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Listo. Vuelve a Mi Organizador. | Done. Go back to the app.</h2>".encode())

        def log_message(self, *args):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Recibir) as servidor:
        servidor.timeout = 0.5
        vuelta = f"http://127.0.0.1:{servidor.server_port}"
        abrir("https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": cliente()["client_id"], "redirect_uri": vuelta, "response_type": "code",
            "scope": f"openid email {PERMISO}", "code_challenge": reto, "code_challenge_method": "S256",
            "state": estado, "access_type": "offline", "prompt": "consent"}))
        limite = time.time() + espera
        while not respuesta and not cancelado.is_set() and time.time() < limite:
            servidor.handle_request()
    if "code" not in respuesta:
        raise Cancelado()
    t = _token({"grant_type": "authorization_code", "code": respuesta["code"],
                "code_verifier": verificador, "redirect_uri": vuelta})
    if PERMISO not in t.get("scope", "") or "refresh_token" not in t:
        raise SinPermiso()  # la persona no marcó la casilla de Drive | Drive box was not ticked
    cuerpo = t.get("id_token", "..").split(".")[1]
    correo = json.loads(base64.urlsafe_b64decode(cuerpo + "=" * (-len(cuerpo) % 4)) or b"{}").get("email", "Google")
    return t["refresh_token"], correo


def cerrar_sesion(llave):
    _pedir("https://oauth2.googleapis.com/revoke", urllib.parse.urlencode({"token": llave}).encode())


def huella(e):
    """Resumen comparable de los datos, sin importar el orden. | Order-independent summary of the data."""
    return json.dumps([{t: sorted(f, key=lambda x: x["uid"]) for t, f in e.get("tablas", {}).items()},
                       sorted(e.get("borrados", []), key=lambda x: x["uid"])], sort_keys=True)


def sincronizar(llave, combinar, exportar):
    """Baja, combina y sube. Devuelve True si cambiaron los datos de esta PC.
    Download, merge, upload. Returns True if local data changed."""
    try:
        token = _token({"grant_type": "refresh_token", "refresh_token": llave})["access_token"]
    except urllib.error.HTTPError as e:
        if e.code in (400, 401):
            raise SinSesion() from e
        raise
    auth = {"Authorization": f"Bearer {token}"}
    consulta = urllib.parse.urlencode({"spaces": "appDataFolder", "q": f"name='{ARCHIVO}'",
                                       "fields": "files(id)", "orderBy": "createdTime"})
    ids = [f["id"] for f in json.loads(_pedir(f"{DRIVE}?{consulta}", cabeceras=auth))["files"]]
    antes, remotos = huella(exportar()), []
    for i in ids:
        remotos.append(json.loads(_pedir(f"{DRIVE}/{i}?alt=media", cabeceras=auth)))
        combinar(remotos[-1])
    ahora = exportar()
    contenido = json.dumps(ahora, ensure_ascii=False).encode("utf-8")
    if not ids:  # primera vez: crear el archivo | first time: create the file
        marca = secrets.token_hex(16)
        meta = json.dumps({"name": ARCHIVO, "parents": ["appDataFolder"]}).encode()
        tipo = b"\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
        cuerpo = (f"--{marca}".encode() + tipo + meta + f"\r\n--{marca}".encode() + tipo + contenido
                  + f"\r\n--{marca}--".encode())
        _pedir(f"{SUBIDA}?uploadType=multipart", cuerpo, {**auth, "Content-Type": f"multipart/related; boundary={marca}"})
    elif len(ids) > 1 or huella(ahora) != huella(remotos[0]):
        _pedir(f"{SUBIDA}/{ids[0]}?uploadType=media", contenido, {**auth, "Content-Type": "application/json"}, "PATCH")
        for i in ids[1:]:  # copias repetidas | duplicate copies
            _pedir(f"{DRIVE}/{i}", cabeceras=auth, metodo="DELETE")
    return huella(ahora) != antes
