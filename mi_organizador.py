"""MAPA DEL ARCHIVO | FILE MAP
1) Python: base de datos, seguridad, ventana y actualizador | database, security, window, updater
2) HTML + CSS: lo que se ve | what you see          (desde | from  HTML = r)
3) JavaScript: lo que pasa al hacer clic | what happens on click   (desde | from <script>)
Más detalle | More details: docs/

Mi Organizador: metas, rutinas, cosas por hacer y eventos. | My Organizer: goals, routines, to-dos and events.
Programa de escritorio (Python + SQLite + pywebview).
"""
import calendar
import datetime as dt
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import base64
import hashlib
import hmac
import io
import re
import secrets
import shutil
import socket
import ssl
import time
import zlib
import urllib.error
import urllib.request

import webview

import nube  # Google Drive
import sincronizacion  # combinar datos entre dispositivos | merge data between devices

try:
    import pystray
except Exception:
    pystray = None
try:
    from PIL import Image, ImageDraw
except Exception:
    Image = None
    pystray = None  # la bandeja necesita Pillow | the tray icon needs Pillow
import importlib.util

# Solo se comprueba que exista; se carga hasta que se usa, para abrir más rápido | only check it exists; load it on first use so the app opens faster
CRIPTO = importlib.util.find_spec("cryptography") is not None

VERSION = "1.0.0-beta.7"
# Repositorio de GitHub ("usuario/nombre"). Lo rellena solo herramientas/compilar.py al publicar. | herramientas/compilar.py fills it in automatically when publishing.
REPO = ""
UPDATE_URL = f"https://github.com/{REPO}/releases/latest/download/version.json" if REPO else ""
TABLAS = ("metas", "rutinas", "todos", "eventos")
PRIO = ("metas", "rutinas", "todos")
REPS = ("No se repite", "Cada semana", "Cada mes", "Cada año")
COLORES = ("bg1", "bg2", "panel", "line", "txt", "acc", "nav", "win")
MODOS = ("cubrir", "ajustar", "mosaico", "centrar")
RANGOS = (("pa", 30, 100, 78), ("rad", 4, 36, 26), ("fs", 80, 130, 100), ("bzoom", 100, 300, 100), ("bgx", 0, 100, 50),
          ("bgy", 0, 100, 50), ("bvelo", 0, 90, 35), ("bblur", 0, 20, 0), ("bbri", 50, 150, 100), ("bsat", 0, 200, 100))
MAGIA = b"MOENC1"
MAX_BLOB = 64 * 2**20
# Ahorro de RAM del motor web (si algo se ve raro, deja esta cadena vacía: "") | saves web engine RAM (if something looks odd, leave this string empty)
ARGS_MEMORIA = "--enable-low-end-device-mode --js-flags=--max-old-space-size=64"


def ruta_db():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".local", "share")
    carpeta = os.path.join(base, "MiOrganizador")
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, "datos.db")


def sumar_meses(f, n):
    m = f.month - 1 + n
    y, m = f.year + m // 12, m % 12 + 1
    return f.replace(year=y, month=m, day=min(f.day, calendar.monthrange(y, m)[1]))


def proxima(fecha, rep, hoy):
    f = dt.date.fromisoformat(fecha)
    if f >= hoy or rep == REPS[0]:
        return f
    if rep == REPS[1]:
        return f + dt.timedelta(days=-(-(hoy - f).days // 7) * 7)
    paso = 1 if rep == REPS[2] else 12
    n = ((hoy.year - f.year) * 12 + hoy.month - f.month) // paso * paso
    c = sumar_meses(f, n)
    return c if c >= hoy else sumar_meses(f, n + paso)


def entero(v, defecto=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return defecto


def dialogo(tipo, **kw):
    fd = getattr(webview, "FileDialog", None)
    t = getattr(fd, tipo) if fd else getattr(webview, tipo + "_DIALOG")
    r = webview.windows[0].create_file_dialog(t, **kw)
    return (r if isinstance(r, str) else r[0]) if r else None


def derivar(clave, sal):
    """Llave de 256 bits a partir de una contraseña (scrypt: lento y costoso de adivinar). | 256-bit key from a password (scrypt: slow and expensive to guess)."""
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=sal, length=32, n=2**15, r=8, p=1).derive(clave.encode("utf-8"))


def cifrar(datos, clave):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    sal, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    return MAGIA + sal + nonce + AESGCM(derivar(clave, sal)).encrypt(nonce, zlib.compress(datos, 6), MAGIA + sal)


def descifrar(blob, clave):
    if blob[:6] != MAGIA:
        raise ValueError("formato")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    sal, nonce = blob[6:22], blob[22:34]
    raw = AESGCM(derivar(clave, sal)).decrypt(nonce, blob[34:], MAGIA + sal)  # falla si la llave o el archivo no son correctos | fails if the key or the file is wrong
    z = zlib.decompressobj()
    out = z.decompress(raw, MAX_BLOB)
    if z.unconsumed_tail:
        raise ValueError("demasiado grande")
    return out


def mi_ventana():
    """Ventana de ESTE programa (no otra con el mismo título). | This program's own window."""
    import ctypes
    from ctypes import wintypes
    u, hallada = ctypes.windll.user32, []

    def revisar(hwnd, _):
        pid, titulo = wintypes.DWORD(), ctypes.create_unicode_buffer(64)
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        u.GetWindowTextW(hwnd, titulo, 64)
        if pid.value == os.getpid() and titulo.value == "Mi Organizador":
            hallada.append(hwnd)
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(revisar), 0)
    return hallada[0] if hallada else None


def encajar(ancho, alto, area):
    """Ajusta el tamaño al espacio libre de la pantalla y centra. | Fit to the screen work area and center."""
    izq, arriba, der, abajo = area
    ancho = min(ancho, int((der - izq) * 0.96))
    alto = min(alto, int((abajo - arriba) * 0.96))
    return izq + (der - izq - ancho) // 2, arriba + (abajo - arriba - alto) // 2, ancho, alto


def centrar_ventana():
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class Monitor(ctypes.Structure):  # datos de la pantalla que pide Windows | screen info
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        u = ctypes.windll.user32
        u.MonitorFromWindow.restype = wintypes.HANDLE
        u.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        for _ in range(100):  # espera a que la ventana exista | wait for the window
            hwnd = mi_ventana()
            if hwnd:
                break
            time.sleep(0.05)
        info, r = Monitor(), wintypes.RECT()
        info.cbSize = ctypes.sizeof(info)
        u.GetMonitorInfoW(u.MonitorFromWindow(hwnd, 2), ctypes.byref(info))  # 2 = pantalla más cercana
        u.GetWindowRect(hwnd, ctypes.byref(r))
        a = info.rcWork  # pantalla sin la barra de tareas | screen minus taskbar
        x, y, w, h = encajar(r.right - r.left, r.bottom - r.top, (a.left, a.top, a.right, a.bottom))
        u.SetWindowPos(hwnd, None, x, y, w, h, 0x0014)  # 0x14 = sin cambiar orden ni foco
    except Exception:
        pass


def contexto_seguro():
    """Conexión segura nueva en cada consulta, verificada por Windows. | Fresh TLS context, verified by the OS."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return ssl.create_default_context()


def proteger(datos, cifrar_):
    """Cifra con tu usuario de Windows (DPAPI) la llave de Google. | Encrypt the Google key for this Windows user."""
    if os.name != "nt":
        return datos
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("pb", ctypes.c_void_p)]

    memoria = ctypes.create_string_buffer(datos, len(datos))
    entrada, salida = Blob(len(datos), ctypes.cast(memoria, ctypes.c_void_p)), Blob()
    funcion = ctypes.windll.crypt32.CryptProtectData if cifrar_ else ctypes.windll.crypt32.CryptUnprotectData
    if not funcion(ctypes.byref(entrada), None, None, None, None, 0, ctypes.byref(salida)):
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(salida.pb, salida.cb)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(salida.pb))


nube.contexto = contexto_seguro


def color_ventana(fondo, texto):
    """Barra de título y borde con los colores del tema (Windows 11; en Windows 10 solo modo oscuro). | Title bar and border use theme colors (Windows 11; Windows 10 only dark mode)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        hwnd = mi_ventana()
        if not hwnd:
            return

        def poner(attr, val):
            v = ctypes.c_int(val)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)

        bgr = lambda h: int(h[5:7] + h[3:5] + h[1:3], 16)
        n = int(fondo[1:], 16)
        oscuro = 0.299 * (n >> 16) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255) < 140
        poner(20, int(oscuro))
        poner(35, bgr(fondo))
        poner(34, bgr(fondo))
        poner(36, bgr(texto))
    except Exception:
        pass


def icono_bandeja():
    for base in (getattr(sys, "_MEIPASS", None), os.path.dirname(os.path.abspath(__file__))):
        ruta = os.path.join(base, "icono.ico") if base else ""
        if ruta and os.path.exists(ruta):
            try:
                return Image.open(ruta)
            except Exception:
                pass
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((4, 4, 60, 60), fill=(139, 108, 255, 255))
    d.ellipse((22, 0, 70, 48), fill=(0, 0, 0, 0))
    return im


def instancia_unica():
    """Permite una sola ventana. Si ya hay otra abierta, le pide mostrarse y devuelve None. | Single instance: if already open, ask it to show itself and return None."""
    if os.name != "nt":
        return 0
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = k.CreateEventW.restype = wintypes.HANDLE
    k.SetEvent.argtypes = [wintypes.HANDLE]
    k.CreateMutexW(None, False, "Local\\MiOrganizadorUnico")  # "mutex": candado con nombre de Windows | mutex = a named Windows lock
    ya_abierto = ctypes.get_last_error() == 183  # 183 = ERROR_ALREADY_EXISTS (ya existe) | it already exists
    evento = k.CreateEventW(None, False, False, "Local\\MiOrganizadorMostrar")  # "evento": timbre entre programas | event = a doorbell between programs
    if ya_abierto:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)  # permite que la otra ventana pase al frente | lets the other window come to the front
        k.SetEvent(evento)
        return None
    return evento


def mostrar_ventana(win):
    win.show()
    minimizada = True
    if os.name == "nt":
        import ctypes
        minimizada = ctypes.windll.user32.IsIconic(mi_ventana())
    if minimizada:  # así una ventana maximizada se queda maximizada | keeps a maximized window maximized
        win.restore()
    win.evaluate_js("pausar(false)")


def escuchar(evento, win):
    """Espera a que alguien intente abrir el programa otra vez y muestra esta ventana. | Wait for a second launch attempt and show this window."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32")
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    while k.WaitForSingleObject(evento, 0xFFFFFFFF) == 0:
        mostrar_ventana(win)


def iniciar_bandeja(win, api):
    estado = {"salir": False}

    def ocultar():
        api.bloquear()
        win.hide()
        win.evaluate_js("pausar(true)")

    def mostrar(*_):
        mostrar_ventana(win)

    def salir(*_):
        estado["salir"] = True
        icono.stop()
        win.destroy()

    def cerrando():
        if api.cerrar_bandeja and not estado["salir"] and not api.saliendo:
            # En otro hilo: llamar a la página desde este evento congelaría la ventana | use another thread: calling the page from this event would freeze the window
            threading.Thread(target=ocultar, daemon=True).start()
            return False
        icono.stop()

    icono = pystray.Icon("MiOrganizador", icono_bandeja(), "Mi Organizador",
                         pystray.Menu(pystray.MenuItem(lambda _: "Open" if api._cfg("idioma") == "en" else "Abrir", mostrar, default=True),
                                     pystray.MenuItem(lambda _: "Quit" if api._cfg("idioma") == "en" else "Salir", salir)))
    win.events.closing += cerrando
    threading.Thread(target=icono.run, daemon=True).start()


def despues(win, api, evento):
    centrar_ventana()
    time.sleep(1)
    if evento:
        threading.Thread(target=escuchar, args=(evento, win), daemon=True).start()
    t = api.tema_actual()
    color_ventana(t.get("win", "#0d1033"), t.get("txt", "#eceaff"))
    if pystray:
        iniciar_bandeja(win, api)


def orden_version(v):
    """Convierte la versión en números comparables. La estable 1.0.0 es mayor que sus betas. | Turn a version into comparable numbers. Stable 1.0.0 is greater than its betas."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-beta\.(\d+))?", str(v))
    if not m:
        raise ValueError(v)
    a, b, c, beta = m.groups()
    return (int(a), int(b), int(c), 0 if beta else 1, int(beta or 0))


class Api:
    def __init__(self):
        self._lock = threading.Lock()
        self._info = {}
        ruta = ruta_db()
        copia = f"{ruta}.antes-{VERSION}"  # copia automática antes de actualizar la base de datos | automatic copy before upgrading the database
        if os.path.exists(ruta) and not os.path.exists(copia):
            shutil.copy2(ruta, copia)
        self._db = sqlite3.connect(ruta, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS metas(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, prog INTEGER DEFAULT 0, prio INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS rutinas(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, freq TEXT,
            on_days INTEGER DEFAULT 1, off_days INTEGER DEFAULT 1, start TEXT, last TEXT, streak INTEGER DEFAULT 0,
            dias TEXT DEFAULT '', prio INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, done INTEGER DEFAULT 0, prio INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, fecha TEXT, hora TEXT DEFAULT '',
            lugar TEXT DEFAULT '', notas TEXT DEFAULT '', repite TEXT DEFAULT 'No se repite');
        CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY, v TEXT);
        """)
        for t, c, d in (("rutinas", "dias", "TEXT DEFAULT ''"), ("rutinas", "prev", "TEXT"), ("metas", "prio", "INTEGER DEFAULT 0"),
                        ("rutinas", "prio", "INTEGER DEFAULT 0"), ("todos", "prio", "INTEGER DEFAULT 0")):
            if c not in self._cols(t):
                self._db.execute(f"ALTER TABLE {t} ADD COLUMN {c} {d}")
        for t in PRIO:
            if self._db.execute(f"SELECT 1 FROM {t} WHERE prio IS NULL OR prio<1 LIMIT 1").fetchone():
                self._renumerar(t)
        sincronizacion.preparar(self._db)  # anota cada cambio | tracks every change
        self.cerrar_bandeja = self._cfg("cerrar_bandeja") == "1"
        self._bloqueada = bool(self._cfg("lock"))
        self._fallos = 0
        self.saliendo = False
        self._db.commit()

    # ---- utilidades internas ---- | internal helpers
    def _cfg(self, k, d=""):
        r = self._db.execute("SELECT v FROM config WHERE k=?", (k,)).fetchone()
        return r[0] if r else d

    def _set_cfg(self, k, v):
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO config(k,v) VALUES(?,?)", (k, v))
            self._db.commit()

    def _cols(self, t):
        return [c[1] for c in self._db.execute(f"PRAGMA table_info({t})")]

    def _orden(self, t):
        return [r[0] for r in self._db.execute(f"SELECT id FROM {t} ORDER BY prio, id DESC")]

    def _renumerar(self, t):
        self._db.executemany(f"UPDATE {t} SET prio=? WHERE id=?", [(n + 1, i) for n, i in enumerate(self._orden(t))])

    def _colocar(self, t, i, pos):
        ids = [x for x in self._orden(t) if x != i]
        pos = max(1, min(len(ids) + 1, entero(pos, len(ids) + 1)))
        ids.insert(pos - 1, i)
        self._db.executemany(f"UPDATE {t} SET prio=? WHERE id=?", [(n + 1, x) for n, x in enumerate(ids)])

    @staticmethod
    def _activa(r, hoy):
        f = r["freq"]
        if f == "Lunes a viernes":
            return hoy.weekday() < 5
        if f == "Fines de semana":
            return hoy.weekday() >= 5
        if f == "Días específicos":
            return str(hoy.weekday()) in (r["dias"] or "").split(",")
        if f == "Intercalado":
            try:
                ini = dt.date.fromisoformat(r["start"])
            except (TypeError, ValueError):
                ini = hoy
            if hoy < ini:
                return False
            ciclo = max(1, r["on_days"] + r["off_days"])
            return (hoy - ini).days % ciclo < r["on_days"]
        return True

    def _racha_viva(self, r, hoy):
        """La racha sigue si no se saltó ningún día en que tocaba hacer la rutina. | The streak survives if no scheduled day was skipped."""
        if not r["last"]:
            return False
        d = dt.date.fromisoformat(r["last"]) + dt.timedelta(1)
        if (hoy - d).days > 60:
            return False
        while d < hoy:
            if self._activa(r, d):
                return False
            d += dt.timedelta(1)
        return True

    # ---- API expuesta a la interfaz ---- | API called by the user interface (JavaScript)
    def listar(self):
        if self._bloqueada:
            return None
        hoy = dt.date.today()
        with self._lock:
            q = lambda t: [dict(x) for x in self._db.execute(f"SELECT * FROM {t} ORDER BY prio, id DESC")]
            rutinas = q("rutinas")
            for r in rutinas:
                r["activa"] = self._activa(r, hoy)
                r["hecha"] = r["last"] == hoy.isoformat()
                if not self._racha_viva(r, hoy):
                    r["streak"] = 0
            todos = q("todos")
            for t in todos:
                t["done"] = bool(t["done"])
            ev = [dict(x) for x in self._db.execute("SELECT * FROM eventos")]
            for e in ev:
                p = proxima(e["fecha"], e["repite"], hoy)
                e["prox"], e["faltan"] = p.isoformat(), (p - hoy).days
                e["pasado"] = e["faltan"] < 0
            ev.sort(key=lambda e: (e["pasado"], -e["faltan"] if e["pasado"] else e["faltan"], e["hora"]))
            return {"metas": q("metas"), "rutinas": rutinas, "todos": todos, "eventos": ev}

    def guardar(self, k, d):
        if self._bloqueada:
            return None
        if k not in TABLAS:
            return False
        texto = (d.get("text") or "").strip()[:120]
        if not texto:
            return False
        if k == "metas":
            c = {"prog": max(0, min(100, entero(d.get("prog"))))}
        elif k == "rutinas":
            dias = ",".join(sorted({x for x in str(d.get("dias") or "").split(",") if x.isdigit() and int(x) <= 6}))
            c = {"freq": d.get("freq") or "Todos los días", "on_days": max(1, min(30, entero(d.get("on_days"), 1))),
                 "off_days": max(1, min(30, entero(d.get("off_days"), 1))),
                 "start": d.get("start") or dt.date.today().isoformat(), "dias": dias}
        elif k == "eventos":
            try:
                dt.date.fromisoformat(d.get("fecha") or "")
            except ValueError:
                return False
            rep = d.get("repite")
            c = {"fecha": d["fecha"], "hora": (d.get("hora") or "")[:5], "lugar": (d.get("lugar") or "")[:80],
                 "notas": (d.get("notas") or "")[:160], "repite": rep if rep in REPS else REPS[0]}
        else:
            c = {}
        c["text"] = texto
        i = d.get("id")
        with self._lock:
            if i:
                self._db.execute(f"UPDATE {k} SET " + ",".join(f"{x}=?" for x in c) + " WHERE id=?", (*c.values(), i))
            else:
                i = self._db.execute(f"INSERT INTO {k}({','.join(c)}) VALUES({','.join('?' * len(c))})", tuple(c.values())).lastrowid
            if k in PRIO and (not d.get("id") or d.get("prio")):
                self._colocar(k, i, d.get("prio"))
            self._db.commit()
        return True

    def borrar(self, k, i):
        if self._bloqueada:
            return None
        if k in TABLAS:
            with self._lock:
                self._db.execute(f"DELETE FROM {k} WHERE id=?", (i,))
                if k in PRIO:
                    self._renumerar(k)
                self._db.commit()
        return True

    def colocar(self, k, i, pos):
        if self._bloqueada:
            return None
        if k in PRIO:
            with self._lock:
                self._colocar(k, i, pos)
                self._db.commit()
        return True

    def ajustar(self, i, delta):
        if self._bloqueada:
            return None
        with self._lock:
            self._db.execute("UPDATE metas SET prog=MAX(0,MIN(100,prog+?)) WHERE id=?", (int(delta), i))
            self._db.commit()
        return True

    def alternar(self, k, i):
        if self._bloqueada:
            return None
        hoy = dt.date.today().isoformat()
        with self._lock:
            if k == "todos":
                self._db.execute("UPDATE todos SET done = 1 - done WHERE id=?", (i,))
            elif k == "rutinas":
                fila = self._db.execute("SELECT * FROM rutinas WHERE id=?", (i,)).fetchone()
                if fila is None:  # ya se borró | already deleted
                    return False
                r = dict(fila)
                if r["last"] == hoy:
                    self._db.execute("UPDATE rutinas SET last=prev, streak=? WHERE id=?", (max(0, r["streak"] - 1), i))
                else:
                    racha = r["streak"] + 1 if self._racha_viva(r, dt.date.today()) else 1
                    self._db.execute("UPDATE rutinas SET prev=last, last=?, streak=? WHERE id=?", (hoy, racha, i))
            self._db.commit()
        return True

    def limpiar(self):
        if self._bloqueada:
            return None
        with self._lock:
            self._db.execute("DELETE FROM todos WHERE done=1")
            self._renumerar("todos")
            self._db.commit()
        return True

    def limpiar_eventos(self):
        if self._bloqueada:
            return None
        with self._lock:
            self._db.execute("DELETE FROM eventos WHERE repite=? AND fecha<?", (REPS[0], dt.date.today().isoformat()))
            self._db.commit()
        return True

    # ---- personalización ---- | customization
    def tema_actual(self):
        try:
            return json.loads(self._cfg("tema", "{}"))
        except ValueError:
            return {}

    def config(self):
        return {"tema": self.tema_actual(), "cerrar_bandeja": self.cerrar_bandeja, "bandeja": pystray is not None, "instalado": bool(getattr(sys, "frozen", False)), "version": VERSION,
                "idioma": self._cfg("idioma", "es")}

    def guardar_idioma(self, idioma):  # "es" o "en" | "es" or "en"
        self._set_cfg("idioma", "en" if idioma == "en" else "es")
        return True

    def guardar_config(self, tema, cerrar):
        try:
            t = json.loads(tema)
        except ValueError:
            return False
        ok = {k: t[k] for k in COLORES if re.fullmatch(r"#[0-9a-fA-F]{6}", str(t.get(k, "")))}
        for k, a, b, d in RANGOS:
            ok[k] = max(a, min(b, entero(t.get(k), d)))
        ok["bmodo"] = t.get("bmodo") if t.get("bmodo") in MODOS else MODOS[0]
        ok["decor"] = bool(t.get("decor"))
        self._set_cfg("tema", json.dumps(ok))
        self._set_cfg("cerrar_bandeja", "1" if cerrar else "0")
        self.cerrar_bandeja = bool(cerrar)
        return True

    def ventana_color(self, fondo, texto):
        if all(re.fullmatch(r"#[0-9a-fA-F]{6}", str(x)) for x in (fondo, texto)):
            color_ventana(fondo, texto)
        return True

    # ---- respaldo cifrado (AES-256-GCM + scrypt) ---- | encrypted backup
    def generar_llave(self):
        a = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        return "-".join("".join(secrets.choice(a) for _ in range(5)) for _ in range(5))

    def respaldar(self, clave):
        if self._bloqueada:
            return None
        if not CRIPTO:
            return {"estado": "sin_cripto"}
        if len(clave or "") < 8:
            return {"estado": "corta"}
        ruta = dialogo("SAVE", save_filename="MiOrganizador.moorg", file_types=("Respaldo cifrado (*.moorg)",))
        if not ruta:
            return {"estado": "cancelado"}
        if not ruta.lower().endswith(".moorg"):
            ruta += ".moorg"
        try:
            with self._lock:
                tablas = {x: [dict(r) for r in self._db.execute(f"SELECT * FROM {x}")] for x in TABLAS}
                cfg = {r[0]: r[1] for r in self._db.execute("SELECT k,v FROM config WHERE k IN ('tema','fondo','cerrar_bandeja','idioma')")}
            datos = json.dumps({"v": 2, "tablas": tablas, "config": cfg}, ensure_ascii=False).encode("utf-8")
            with open(ruta + ".tmp", "wb") as f:
                f.write(cifrar(datos, clave))
            os.replace(ruta + ".tmp", ruta)
        except Exception:
            return {"estado": "error"}
        return {"estado": "ok"}

    def restaurar(self, clave):
        if self._bloqueada:
            return None
        if not CRIPTO:
            return {"estado": "sin_cripto"}
        ruta = dialogo("OPEN", file_types=("Respaldo cifrado (*.moorg)",))
        if not ruta:
            return {"estado": "cancelado"}
        try:
            with open(ruta, "rb") as f:
                blob = f.read(MAX_BLOB + 1)
            if len(blob) > MAX_BLOB:
                raise ValueError("grande")
            d = json.loads(descifrar(blob, clave or ""))
            tablas, cfg = d["tablas"], d.get("config", {})
        except Exception:
            return {"estado": "clave"}
        try:
            with self._lock:
                for t in TABLAS:
                    cols = self._cols(t)
                    self._db.execute(f"DELETE FROM {t}")
                    for r in tablas.get(t, []):
                        r = {c: v for c, v in r.items() if c in cols}
                        self._db.execute(f"INSERT INTO {t}({','.join(r)}) VALUES({','.join('?' * len(r))})", tuple(r.values()))
                sincronizacion.marcar_todo(self._db)
                for k in ("tema", "fondo", "cerrar_bandeja", "idioma"):
                    if isinstance(cfg.get(k), str):
                        self._db.execute("INSERT OR REPLACE INTO config(k,v) VALUES(?,?)", (k, cfg[k]))
                self._db.commit()
            self.cerrar_bandeja = self._cfg("cerrar_bandeja") == "1"
        except Exception:
            self._db.rollback()
            return {"estado": "error"}
        return {"estado": "ok"}

    # ---- imagen de fondo ---- | background image
    def elegir_fondo(self):
        if self._bloqueada:
            return None
        ruta = dialogo("OPEN", file_types=("Imágenes (*.jpg;*.jpeg;*.png)",))
        if not ruta:
            return {"estado": "cancelado"}
        try:
            if os.path.getsize(ruta) > 25 * 2**20:
                return {"estado": "grande"}
            if Image:
                with Image.open(ruta) as im:
                    im = im.convert("RGB")
                    im.thumbnail((1920, 1080))  # menos RAM: nunca se guarda mayor que Full HD | less RAM: never stored larger than Full HD
                    buf = io.BytesIO()
                    im.save(buf, "JPEG", quality=82, optimize=True)
                datos, mime = buf.getvalue(), "jpeg"
            else:
                if os.path.getsize(ruta) > 3 * 2**20:
                    return {"estado": "grande"}
                with open(ruta, "rb") as f:
                    datos = f.read()
                mime = "png" if ruta.lower().endswith(".png") else "jpeg"
            url = f"data:image/{mime};base64," + base64.b64encode(datos).decode()
        except Exception:
            return {"estado": "error"}
        self._set_cfg("fondo", url)
        return {"estado": "ok", "url": url}

    def fondo(self):
        return None if self._bloqueada else self._cfg("fondo")

    def quitar_fondo(self):
        if not self._bloqueada:
            with self._lock:
                self._db.execute("DELETE FROM config WHERE k='fondo'")
                self._db.commit()
        return True

    # ---- contraseña al abrir ---- | password on startup
    def _verificar(self, clave):
        try:
            d = json.loads(self._cfg("lock"))
            return hmac.compare_digest(derivar(clave or "", base64.b64decode(d["s"])), base64.b64decode(d["h"]))
        except Exception:
            return False

    def bloqueo_estado(self):
        return {"activo": bool(self._cfg("lock")), "bloqueada": self._bloqueada}

    def desbloquear(self, clave):
        time.sleep(min(10, self._fallos * 1.5))  # freno contra fuerza bruta | slows down brute-force guessing
        if self._verificar(clave):
            self._bloqueada, self._fallos = False, 0
            return True
        self._fallos += 1
        return False

    def bloquear(self):
        if self._cfg("lock"):
            self._bloqueada = True
        return True

    def poner_clave(self, actual, nueva):
        if self._bloqueada or not CRIPTO:
            return {"estado": "error"}
        if self._cfg("lock") and not self._verificar(actual):
            return {"estado": "mala"}
        if len(nueva or "") < 6:
            return {"estado": "corta"}
        sal = secrets.token_bytes(16)
        self._set_cfg("lock", json.dumps({"s": base64.b64encode(sal).decode(), "h": base64.b64encode(derivar(nueva, sal)).decode()}))
        return {"estado": "ok"}

    def quitar_clave(self, actual):
        if self._bloqueada or not self._verificar(actual):
            return {"estado": "mala"}
        with self._lock:
            self._db.execute("DELETE FROM config WHERE k='lock'")
            self._db.commit()
        return {"estado": "ok"}

    # ---- sincronización con Google | Google sync ----
    _sincronizando = threading.Lock()
    _cancelar = threading.Event()

    def _borrar_sesion(self):
        with self._lock:
            self._db.execute("DELETE FROM config WHERE k IN ('google','google_correo','google_ultima')")
            self._db.commit()

    def _llave(self):
        guardada = self._cfg("google")
        return proteger(base64.b64decode(guardada), False).decode() if guardada else ""

    def nube_estado(self):
        return {"disponible": nube.cliente() is not None, "correo": self._cfg("google_correo"),
                "ultima": self._cfg("google_ultima")}

    def nube_entrar(self):
        if self._bloqueada:
            return None
        self._cancelar.clear()
        try:
            llave, correo = nube.iniciar_sesion(self._cancelar)
            self._set_cfg("google", base64.b64encode(proteger(llave.encode(), True)).decode())
            self._set_cfg("google_correo", correo)
        except nube.Cancelado:
            return {"estado": "cancelado"}
        except nube.SinPermiso:
            return {"estado": "sin_permiso"}
        except (urllib.error.URLError, TimeoutError):
            return {"estado": "sin_internet"}
        except Exception:
            return {"estado": "error"}
        return {"estado": "ok"}

    def nube_cancelar(self):
        self._cancelar.set()
        return True

    def nube_salir(self):
        if self._bloqueada:
            return None
        try:
            nube.cerrar_sesion(self._llave())
        except Exception:
            pass  # sin internet también se borra de esta PC | removed locally even when offline
        self._borrar_sesion()
        return {"estado": "ok"}

    def sincronizar(self):
        if self._bloqueada or not self._cfg("google"):
            return None
        if not self._sincronizando.acquire(blocking=False):  # ya hay una en curso | already running
            return None

        def combinar(datos):
            with self._lock:
                sincronizacion.combinar(self._db, datos)

        def exportar():
            with self._lock:
                return sincronizacion.exportar(self._db)

        try:
            cambios = nube.sincronizar(self._llave(), combinar, exportar)
            self._set_cfg("google_ultima", dt.datetime.now().strftime("%d/%m %H:%M"))
        except nube.SinSesion:
            self._borrar_sesion()
            return {"estado": "sin_sesion"}
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            return {"estado": "sin_internet"}
        except Exception:
            return {"estado": "error"}
        finally:
            self._sincronizando.release()
        return {"estado": "ok", "cambios": cambios}

    # ---- desinstalar ---- | uninstall
    def desinstalar(self):
        """Abre el desinstalador (unins000.exe, creado por el instalador) y cierra el programa. | Open the uninstaller (created by the installer) and close the app."""
        if self._bloqueada:
            return None
        exe = os.path.join(os.path.dirname(sys.executable), "unins000.exe")
        if not getattr(sys, "frozen", False):
            return {"estado": "no_instalado"}
        if not os.path.exists(exe):
            return {"estado": "sin_desinstalador"}
        subprocess.Popen([exe])
        self.saliendo = True
        webview.windows[0].destroy()
        return {"estado": "ok"}

    # ---- actualizador ---- | updater
    def _tipo_error(self, e):
        """Traduce un fallo de red a un tipo de error que la persona pueda entender. | Turn a network failure into an error type a person can understand."""
        if isinstance(e, urllib.error.HTTPError):  # el servidor contestó, pero con error (404 = no existe) | the server answered with an error (404 = not found)
            return {"estado": "sin_publicacion" if e.code == 404 else "servidor", "version": VERSION}
        razon = getattr(e, "reason", e)
        if isinstance(razon, ssl.SSLError):  # SSL = la conexión segura (https) | SSL = the secure connection
            return {"estado": "certificado", "version": VERSION}
        try:  # ¿hay internet? Se intenta llegar a un servidor muy estable (1.1.1.1), sin enviar datos | without sending any data
            socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        except OSError:
            return {"estado": "sin_internet", "version": VERSION}
        return {"estado": "lento" if isinstance(razon, TimeoutError) else "sin_github", "version": VERSION}

    def buscar_actualizacion(self):
        if not UPDATE_URL:
            return {"estado": "sin_url", "version": VERSION}
        try:
            with urllib.request.urlopen(urllib.request.Request(UPDATE_URL, headers={"Cache-Control": "no-cache"}),
                                        timeout=8, context=contexto_seguro()) as r:
                info = json.loads(r.read(100_000))
            nueva = orden_version(info["version"])
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as e:
            return self._tipo_error(e)
        except Exception:
            return {"estado": "archivo", "version": VERSION}
        self._info = info
        actual = orden_version(VERSION)
        if nueva > actual:
            return {"estado": "nueva", "version": str(info["version"])}
        return {"estado": "al_dia", "version": VERSION}

    def actualizar(self):
        """Descarga el instalador, comprueba su huella SHA-256 y lo ejecuta en silencio. | Download the installer, verify its SHA-256 fingerprint and run it silently."""
        url = str(self._info.get("url", ""))
        esperado = str(self._info.get("sha256", "")).lower()
        if not getattr(sys, "frozen", False):
            return {"estado": "no_instalado"}
        # Solo se aceptan descargas de las publicaciones de tu propio repositorio | only downloads from your own repository releases are accepted
        if not url.startswith(f"https://github.com/{REPO}/releases/download/") or not re.fullmatch(r"[0-9a-f]{64}", esperado):
            return {"estado": "archivo"}
        try:
            nuevo = os.path.join(tempfile.mkdtemp(), "Instalar_MiOrganizador.exe")
            huella = hashlib.sha256()
            with urllib.request.urlopen(url, timeout=30, context=contexto_seguro()) as r, open(nuevo, "wb") as f:
                for bloque in iter(lambda: r.read(1 << 20), b""):
                    f.write(bloque)
                    huella.update(bloque)
            if not hmac.compare_digest(huella.hexdigest(), esperado):
                os.remove(nuevo)
                return {"estado": "hash"}
            subprocess.Popen([nuevo, "/SILENT", "/NORESTART", "/CLOSEAPPLICATIONS"])
            self.saliendo = True
            webview.windows[0].destroy()
        except (urllib.error.URLError, TimeoutError, ConnectionError, ssl.SSLError) as e:
            return self._tipo_error(e)
        except OSError:
            return {"estado": "disco"}
        except Exception:
            return {"estado": "error"}
        return {"estado": "ok"}


HTML = r"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Mi Organizador</title>
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:">
<style>
:root{--bg1:#0d1033;--bg2:#3a2272;--panel:rgba(20,18,50,.78);--ps:#141232;--line:#8b6cff;--acc:#8b6cff;--nav:#1b1748;--txt:#eceaff;--mut:color-mix(in srgb,var(--txt) 58%,transparent);--rad:26px;--stars:radial-gradient(circle at 84% 9%,#fff 0 22px,#dfe6ff 23px 34px,transparent 35px),radial-gradient(1px 1px at 20% 15%,#fff,transparent),radial-gradient(1px 1px at 45% 8%,#fff,transparent),radial-gradient(1.5px 1.5px at 65% 22%,#fff,transparent),radial-gradient(1px 1px at 10% 40%,#fff,transparent),radial-gradient(1px 1px at 92% 35%,#fff,transparent);--ok:#3ddc84;--gold:#ffc233;--blue:#4cb6ff;--danger:#ff6b8a}
*{box-sizing:border-box}
html,body{min-height:100%}
html{font-size:calc(16px*var(--fs,1))}
body{margin:0;font-family:"Segoe UI",Nunito,system-ui,sans-serif;color:var(--txt);background:var(--bg1)}
body::before{content:"";position:fixed;inset:0;z-index:-1;background:var(--stars),linear-gradient(180deg,var(--bg1),var(--bg2))}
main{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;padding:60px 20px 64px;max-width:1700px;margin:0 auto}
@media(max-width:1250px){main{grid-template-columns:repeat(2,minmax(0,1fr))}}
.panel{background:var(--panel);border:2px solid var(--line);border-radius:var(--rad);box-shadow:0 0 28px color-mix(in srgb,var(--line) 35%,transparent);display:flex;flex-direction:column;height:calc(100vh - 124px);min-height:400px}
.ph{display:flex;align-items:center;gap:10px;padding:14px 16px 10px;border-bottom:1px solid rgba(255,255,255,.12);margin:0 6px}
.ph .ic{font-size:1.5rem}.ph h2{font-size:1.05rem;margin:0;flex:1;font-weight:700}
.add{background:none;border:0;color:var(--txt);font-size:1.8rem;line-height:1;cursor:pointer;border-radius:10px;width:38px;height:38px}
.add:hover,.ib:hover{background:rgba(255,255,255,.12)}
.list{list-style:none;margin:0;padding:10px 12px;overflow:auto;flex:1}
.item{padding:9px 10px;margin-bottom:8px;background:rgba(255,255,255,.06);border:1px solid transparent;border-radius:14px}
.item.off{opacity:.5}
.item.bst{border-color:rgba(255,194,51,calc(.95*var(--b)));box-shadow:0 0 calc(22px*var(--b)) rgba(255,194,51,calc(.7*var(--b)));animation:pulso 1.6s ease-in-out infinite}
@keyframes pulso{50%{background:rgba(255,194,51,.16)}}
.top{display:flex;align-items:center;gap:9px}
.body{flex:1;min-width:0}.t{overflow-wrap:anywhere}
.item.done .t{text-decoration:line-through;color:var(--mut)}
.sub{font-size:.8rem;color:var(--mut);margin-top:2px;overflow-wrap:anywhere}
.rk{flex:none;min-width:30px;text-align:center;font-size:.75rem;font-weight:700;padding:3px 6px;border-radius:9px;background:color-mix(in srgb,var(--acc) 35%,transparent);color:var(--txt)}
.pg{display:flex;align-items:center;gap:6px;margin-top:6px}.pg b{font-size:.8rem;min-width:38px;text-align:right}
.bar{flex:1;height:8px;background:rgba(255,255,255,.14);border-radius:9px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--gold),#ff9d3d);transition:width .2s}
.chk{appearance:none;width:24px;height:24px;border:2px solid var(--line);border-radius:7px;cursor:pointer;flex:none;display:grid;place-content:center}
.chk:checked{background:var(--ok);border-color:var(--ok)}.chk:checked::after{content:"✓";color:#0b2a17;font-weight:800}
.chk:disabled{opacity:.4;cursor:default}
.acts{display:flex;justify-content:flex-end;gap:2px;margin-top:2px;opacity:0;transition:opacity .2s}
.item:hover .acts,.item:focus-within .acts{opacity:1}
@media(hover:none){.acts{opacity:.6}}
.ib{background:none;border:0;color:var(--mut);cursor:pointer;font-size:.9rem;padding:4px 7px;border-radius:8px;min-width:28px}
.cal{flex:none;width:44px;text-align:center;border-radius:10px;background:rgba(76,182,255,.18);padding:4px 0;line-height:1.1}
.cal b{display:block;font-size:1.15rem}.cal span{font-size:.7rem;text-transform:uppercase;color:var(--blue)}
.cd{display:inline-block;margin-top:4px;font-size:.75rem;font-weight:700;padding:2px 8px;border-radius:9px;background:rgba(255,255,255,.12)}
.cd.hoy{background:var(--ok);color:#0b2a17}.cd.pronto{background:var(--gold);color:#3a2900}
form.ed{display:flex;flex-direction:column;gap:8px;width:100%}
input[type=text],input[type=number],input[type=date],input[type=time],input[type=password],select{width:100%;background:#120f33;color:var(--txt);border:1px solid var(--line);border-radius:10px;padding:8px 10px;font:inherit;color-scheme:dark}
input[type=range]{width:100%;accent-color:var(--gold)}
.row{display:flex;gap:8px}.row label{flex:1}
label.sub,.sub label{display:block}
.btn{border:0;border-radius:10px;padding:8px 14px;font:inherit;font-weight:600;cursor:pointer;background:var(--acc);color:#fff}.btn.g{background:rgba(255,255,255,.12)}
.dchip{position:relative;flex:1}.dchip input{position:absolute;opacity:0;inset:0;cursor:pointer}.dchip span{display:block;text-align:center;padding:8px 0;border:1px solid var(--line);border-radius:10px}.dchip input:checked+span{background:var(--acc);color:#fff}.dchip input:focus-visible+span{outline:2px solid var(--blue)}.err{color:var(--danger)!important}
.empty{color:var(--mut);text-align:center;padding:30px 10px}
.foot{padding:0 16px 12px;text-align:right}
:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
#tabs,#tablero{display:none}
.tab{flex:1;border:0;background:none;color:var(--mut);font:inherit;font-weight:600;font-size:.78rem;padding:9px 2px;border-radius:12px 12px 0 0;cursor:pointer;position:relative}
.tab.on{background:var(--ps);color:var(--txt)}
.tab.dot::after{content:"";position:absolute;top:6px;right:6px;width:8px;height:8px;border-radius:50%;background:var(--gold);box-shadow:0 0 8px var(--gold)}
#tablero{perspective:600px;background:#05060f;border:2px solid var(--line);border-radius:12px;padding:6px 8px;font-family:Consolas,"Courier New",monospace;font-size:.78rem;color:#ffd54a;min-height:122px}
.fr{display:flex;gap:10px;height:26px;align-items:center;border-bottom:1px solid rgba(255,255,255,.08);overflow:hidden;white-space:nowrap}
.fr b{flex:none;min-width:104px}.fr b.ok{color:var(--ok)}.fr b.go{color:#ff7a59}.fr b.mut{color:#7d7aa8}
.fr span{flex:1;min-width:0;overflow:hidden;text-transform:uppercase}
.fr i{display:inline-block;font-style:normal}
.item.bst::before{content:attr(data-m);display:block;font-size:.78rem;color:var(--gold);margin-bottom:4px;opacity:min(1,calc(var(--b)*2))}
.row{flex-wrap:wrap}
#pers{position:fixed;inset:0;z-index:20;background:rgba(0,0,0,.55);display:grid;place-items:center}
#pers[hidden]{display:none}
#pers .card{background:var(--ps);border:2px solid var(--line);border-radius:var(--rad);padding:18px;width:min(420px,92vw);max-height:86vh;overflow:auto}
#pers h3{margin:0 0 10px}
.pf{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:8px 0;font-size:.9rem}
.pf input[type=color]{width:46px;height:28px;padding:0;border:1px solid var(--line);border-radius:6px;background:none}
.pf input[type=range]{width:50%}.pf select{width:auto}.pf input[type=password],.pf input[type=text]{width:55%}
#pers h4{margin:14px 0 2px;font-size:.95rem}
#fondo{position:fixed;inset:-30px;z-index:-1;display:none;background-repeat:no-repeat}
#fondo::after{content:"";position:absolute;inset:0;background:var(--velo,transparent)}
#dlg{position:fixed;inset:0;z-index:25;background:rgba(0,0,0,.6);display:grid;place-items:center}
#lock{position:fixed;inset:0;z-index:40;background:var(--bg1);display:grid;place-items:center}
#dlg[hidden],#lock[hidden]{display:none}
#dlg .card,#lock .card{background:var(--ps);border:2px solid var(--line);border-radius:var(--rad);padding:18px;width:min(400px,92vw);display:flex;flex-direction:column;gap:10px}
#dlg h3,#lock h3{margin:0}
@media(max-width:700px){
 main{grid-template-columns:1fr;padding:6px 10px 58px}
 #tabs{display:flex;position:sticky;top:0;z-index:5;background:var(--nav);padding:6px 6px 0;gap:3px}
 #tablero{display:block;margin:8px 10px 0}
 .panel:not(.act){display:none}
 .panel{height:calc(100vh - 262px);min-height:260px}
 #pers .card.menu{flex-direction:column}.menu nav{flex-direction:row;flex-wrap:wrap;min-width:0}
}
#menu{position:fixed;right:14px;bottom:12px;width:44px;height:44px;border-radius:50%;border:1px solid var(--line);background:var(--nav);color:var(--txt);font-size:1.3rem;cursor:pointer;opacity:.35;transition:opacity .2s}
#menu:hover,#menu:focus-visible{opacity:1}
#aviso{position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:50;background:var(--nav);border:1px solid var(--line);border-radius:12px;padding:8px 14px;font-size:.85rem;opacity:0;pointer-events:none;transition:opacity .3s}
#aviso.ver{opacity:1}
#pers .card.menu{display:flex;gap:16px;width:min(660px,94vw);height:min(540px,88vh);overflow:hidden;padding:14px}
.menu nav{display:flex;flex-direction:column;gap:4px;min-width:175px}
.menu section{flex:1;min-height:0;display:flex;flex-direction:column}
.menu .cont{flex:1;overflow:auto;padding-right:6px}
.mi{border:0;background:none;color:var(--mut);font:inherit;text-align:left;padding:9px 10px;border-radius:10px;cursor:pointer}
.mi.on{background:var(--acc);color:#fff}
.menu .fin{display:flex;justify-content:flex-end;padding-top:10px}
.giro{width:40px;height:40px;margin:22px auto 8px;border:4px solid rgba(255,255,255,.15);border-top-color:var(--acc);border-radius:50%;animation:giro 1s linear infinite}
@keyframes giro{to{transform:rotate(360deg)}}
/* content-visibility: el navegador no dibuja los elementos que están fuera de la vista | the browser skips drawing off-screen items */
.list.larga .item:not(.bst){content-visibility:auto;contain-intrinsic-size:auto 95px}
@media(max-width:700px){.menu nav{flex-direction:row;flex-wrap:wrap;min-width:0}.menu .mi{padding:6px 8px;font-size:.85rem}}
</style></head><body>
<div id="fondo"></div>
<nav id="tabs" aria-label="Ficheros"></nav>
<div id="tablero" aria-hidden="true"></div>
<main>
<section class="panel" id="metas"></section>
<section class="panel" id="rutinas"></section>
<section class="panel" id="todos"></section>
<section class="panel" id="eventos"></section>
</main>
<button id="menu" title="Menú" aria-label="Abrir menú">☰</button>
<div id="aviso" role="status"></div>
<div id="pers" hidden></div>
<div id="dlg" hidden></div>
<div id="lock" hidden><form id="lkf" class="card"><h3>🔒 Mi Organizador</h3><input id="lk" type="password" autocomplete="off" placeholder="Contraseña" aria-label="Contraseña"><button class="btn">Entrar</button><div id="lkm" class="sub"></div></form></div>
<script>
const ESPERA_MIN=3, ESPERA_MAX=25, DECAY_MIN=[3,8]; // minutos: espera aleatoria entre sorpresas y cuánto tardan en volver a su lugar | minutes: random wait between surprises, and time to sink back
const cfg={metas:{icon:"🏆",title:"Mis Metas",empty:"Aún no tienes metas. Pulsa + para crear la primera."},
rutinas:{icon:"🔄",title:"Mis Rutinas",empty:"Sin rutinas. Pulsa + para añadir una."},
todos:{icon:"✅",title:"Cosas por Hacer del Día",empty:"Nada pendiente. Pulsa + para añadir una tarea."},
eventos:{icon:"📅",title:"Eventos",empty:"Sin eventos. Pulsa + para añadir uno."}};
// ---- idioma | language ----
// El español es la clave; EN guarda su traducción | Spanish is the key; EN holds the translation
const EN={"☁️ Sincronizar": "☁️ Sync", "Esta versión todavía no tiene configurado Google.": "Google is not set up in this version yet.", "Termina de iniciar sesión en tu navegador…": "Finish signing in in your browser…", "Tus metas, rutinas, tareas y eventos se guardan en una carpeta privada de tu Google Drive.": "Your goals, routines, tasks and events are stored in a private folder of your Google Drive.", "Iniciar sesión con Google": "Sign in with Google", "Última sincronización: ": "Last sync: ", "Sincronizar ahora": "Sync now", "Cerrar sesión": "Sign out", "Sincronizando…": "Syncing…", "Sin conexión. Se sincronizará más tarde.": "Offline. It will sync later.", "La sesión de Google terminó. Inicia sesión otra vez.": "Your Google session ended. Sign in again.", "Faltó marcar el permiso de Google Drive. Inténtalo de nuevo.": "The Google Drive permission was not ticked. Try again.", "No se pudo sincronizar. Inténtalo más tarde.": "Could not sync. Try again later.",
"Mis Metas":"My Goals",
"Mis Rutinas":"My Routines",
"Cosas por Hacer del Día":"Today's To-Do",
"Eventos":"Events",
"Metas":"Goals",
"Rutinas":"Routines",
"Cosas por hacer":"To-do",
"Añadir":"Add",
"Prioridad (1 = la más alta)":"Priority (1 = highest)",
"Progreso":"Progress",
"Frecuencia":"Frequency",
"Todos los días":"Every day",
"Días específicos":"Specific days",
"Lunes a viernes":"Monday to Friday",
"Fines de semana":"Weekends",
"Intercalado":"Alternating",
"No se repite":"Does not repeat",
"Cada semana":"Every week",
"Cada mes":"Every month",
"Cada año":"Every year",
"Elige al menos un día":"Pick at least one day",
"Días sí":"Days on",
"Días no":"Days off",
"Primer día activo":"First active day",
"Fecha":"Date",
"Hora":"Time",
"Lugar (opcional)":"Place (optional)",
"Notas (opcional)":"Notes (optional)",
"Repetir":"Repeat",
"¿Qué evento es?":"What is the event?",
"Escribe aquí…":"Type here…",
"Guardar":"Save",
"Cancelar":"Cancel",
"Aceptar":"OK",
"Subir prioridad":"Raise priority",
"Más prioridad":"More priority",
"Bajar prioridad":"Lower priority",
"Menos prioridad":"Less priority",
"Editar":"Edit",
"Borrar":"Delete",
"¿Borrar?":"Delete?",
"Posición de prioridad":"Priority position",
"Restar 1%":"Subtract 1%",
"Sumar 1%":"Add 1%",
"Hecha":"Done",
"Completada":"Completed",
"descansa":"rest day",
"racha":"streak",
"Borrar completadas":"Clear completed",
"Borrar pasados":"Clear past",
"Ya pasó":"Past",
"Hoy":"Today",
"Mañana":"Tomorrow",
"✓ Hecha":"✓ Done",
"Te toca":"Your turn",
"Descanso":"Rest",
"✓ Lista":"✓ Done",
"Empieza aquí":"Start here",
"Después":"Next",
"Más tarde":"Later",
"✓ Pasó":"✓ Past",
"✨ ¿Y si empiezas por esto?":"✨ How about starting here?",
"🎲 Quizá hoy toca esto":"🎲 Maybe it's time for this",
"🌙 Un empujoncito: mira esto":"🌙 A little nudge: look at this",
"⭐ Coincidencia: esto te esperaba":"⭐ Coincidence: this was waiting for you",
"🍀 Prueba con esto ahora":"🍀 Try this now",
"🎨 Apariencia":"🎨 Appearance",
"🖼️ Fondo":"🖼️ Background",
"🔒 Seguridad":"🔒 Security",
"💾 Respaldo":"💾 Backup",
"⚙️ General":"⚙️ General",
"🔄 Actualizaciones":"🔄 Updates",
"Noche":"Night",
"Bosque":"Forest",
"Atardecer":"Sunset",
"Océano":"Ocean",
"Carbón":"Charcoal",
"Fondo (arriba)":"Background (top)",
"Fondo (abajo)":"Background (bottom)",
"Recuadros":"Panels",
"Transparencia de recuadros":"Panel opacity",
"Borde de recuadros":"Panel border",
"Texto":"Text",
"Botones y acentos":"Buttons and accents",
"Barras de navegación":"Navigation bars",
"Barra y borde de la ventana":"Window title bar and border",
"Esquinas":"Corners",
"Tamaño del texto":"Text size",
"Luna y estrellas":"Moon and stars",
"Ajuste":"Fit",
"Cubrir pantalla":"Fill screen",
"Ajustar completa":"Fit whole image",
"Mosaico":"Tile",
"Tamaño original":"Original size",
"Posición horizontal":"Horizontal position",
"Posición vertical":"Vertical position",
"Oscurecer (para leer mejor)":"Darken (easier reading)",
"Desenfoque":"Blur",
"Brillo":"Brightness",
"Saturación (0 = blanco y negro)":"Saturation (0 = black and white)",
"Elegir imagen…":"Choose image…",
"Quitar":"Remove",
"Contraseña para abrir el programa.":"Password to open the app.",
"Cambiar contraseña":"Change password",
"Poner contraseña":"Set password",
"Guarda o recupera todos tus datos en un archivo cifrado (.moorg).":"Save or restore all your data in an encrypted file (.moorg).",
"Respaldar":"Back up",
"Restaurar":"Restore",
"Al cerrar con la X":"When closing with X",
"Salir del programa":"Quit the app",
"Seguir en la bandeja":"Keep in the tray",
"Minimizar deja el programa en la barra de tareas.":"Minimize keeps the app on the taskbar.",
"Desinstalar Mi Organizador":"Uninstall Mi Organizador",
"¿Seguro? Pulsa otra vez":"Sure? Press again",
"Versión instalada: ":"Installed version: ",
"Aún no se ha comprobado.":"Not checked yet.",
"Actualizar ahora":"Update now",
"Buscar actualizaciones":"Check for updates",
"Restablecer":"Reset",
"Cerrar":"Close",
"Contraseña":"Password",
"Entrar":"Unlock",
"Menú":"Menu",
"Contraseña incorrecta":"Wrong password",
"Escribe algo antes de guardar":"Write something before saving",
"Algo falló. Inténtalo de nuevo.":"Something failed. Try again.",
"La imagen es demasiado grande":"The image is too large",
"No se pudo leer la imagen":"Could not read the image",
"Respaldo cifrado":"Encrypted backup",
"Llave":"Key",
"Repetir llave":"Repeat key",
"Elige una llave de al menos 8 caracteres o genera una y guárdala. Sin la llave NO se puede recuperar el respaldo.":"Choose a key of at least 8 characters, or generate one and keep it safe. Without it the backup CANNOT be recovered.",
"🎲 Generar llave segura":"🎲 Generate a secure key",
"Las llaves no coinciden":"The keys do not match",
"Respaldo cifrado guardado":"Encrypted backup saved",
"La llave debe tener al menos 8 caracteres":"The key needs at least 8 characters",
"Falta el módulo de cifrado":"Encryption module is missing",
"No se pudo guardar":"Could not save",
"Restaurar respaldo":"Restore backup",
"Llave del respaldo":"Backup key",
"Esto reemplazará tus datos actuales.":"This will replace your current data.",
"Datos restaurados":"Data restored",
"Llave incorrecta o archivo dañado":"Wrong key or damaged file",
"No se pudo restaurar":"Could not restore",
"Quitar contraseña":"Remove password",
"Contraseña actual":"Current password",
"Contraseña al abrir":"Startup password",
"Actual":"Current",
"Nueva (mín. 6)":"New (min. 6)",
"Repetir":"Repeat",
"Las contraseñas no coinciden":"Passwords do not match",
"Listo":"Done",
"Mínimo 6 caracteres":"At least 6 characters",
"No disponible":"Not available",
"Solo disponible en el programa instalado":"Only available in the installed app",
"No se encontró el desinstalador":"Uninstaller not found",
"Buscando actualización…":"Checking for updates…",
"Descargando e instalando… no cierres el programa":"Downloading and installing… do not close the app",
"✅ Estás al día":"✅ You are up to date",
"🎉 Hay una versión nueva: ":"🎉 A new version is available: ",
". Ábrela en ☰ → Actualizaciones":". Open ☰ → Updates",
"Esta copia no sabe dónde buscar. Instala la versión publicada en GitHub.":"This copy does not know where to look. Install the version published on GitHub.",
"📡 No hay conexión a internet. Revisa tu Wi-Fi o cable.":"📡 No internet connection. Check your Wi-Fi or cable.",
"Hay internet, pero no se pudo llegar a GitHub.":"You are online, but GitHub could not be reached.",
"⏳ La conexión tardó demasiado. Inténtalo de nuevo.":"⏳ The connection took too long. Try again.",
"GitHub respondió con un error. Inténtalo más tarde.":"GitHub returned an error. Try later.",
"Todavía no hay ninguna versión publicada.":"No version has been published yet.",
"No se pudo crear una conexión segura. Corrige la fecha y hora de tu PC y vuelve a buscar.":"Secure connection failed. Fix your PC date and time, then check again.",
"La información de la actualización está incompleta o dañada.":"The update information is incomplete or damaged.",
"⚠️ La descarga no pasó la verificación de seguridad y se canceló.":"⚠️ The download failed the security check and was cancelled.",
"No se pudo guardar la descarga. Revisa el espacio en disco.":"Could not save the download. Check disk space.",
"Solo funciona en el programa instalado.":"Only works in the installed app.",
"Algo falló al actualizar.":"The update failed."};
let idioma="es";
const tr=s=>idioma==="en"?(EN[s]??s):s; // "tr" = traducir | translate
const K=Object.keys(cfg),P3=K.slice(0,3);
const esPend={metas:x=>x.prog<100,rutinas:x=>x.activa&&!x.hecha,todos:x=>!x.done};
let data={metas:[],rutinas:[],todos:[],eventos:[]},editing={},boost=null,ultimo=null,pausa=false,tab="metas",bi=0;K.forEach(k=>editing[k]=null);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const iso=()=>{const d=new Date();return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0")};
const dias=n=>n+(idioma==="en"?(n==1?" day":" days"):(n==1?" día":" días"));
const FREQS=["Todos los días","Días específicos","Lunes a viernes","Fines de semana","Intercalado"];
const REP=["No se repite","Cada semana","Cada mes","Cada año"];
const NOM=["Lun","Mar","Mié","Jue","Vie","Sáb","Dom"],MES=["ene","feb","mar","abr","may","jun","jul","ago","sep","oct","nov","dic"];
const freqTxt=r=>r.freq==="Intercalado"?dias(r.on_days)+(idioma==="en"?" on, ":" sí, ")+dias(r.off_days)+(idioma==="en"?" off":" no"):r.freq==="Días específicos"?(r.dias||"").split(",").filter(Boolean).map(i=>nom()[i]).join(", "):tr(r.freq);
function nom(){return idioma==="en"?["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]:NOM}
const mes=i=>(idioma==="en"?["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]:MES)[i];
const call=async(m,...a)=>{await window.pywebview.api[m](...a);await cargar();pronto()};
const firma={}; // "huella" de los datos que ya están dibujados en cada panel | fingerprint of the data already drawn in each panel
async function cargar(){const d=await window.pywebview.api.listar();if(!d)return;data=d;
 const cambiados=K.filter(k=>{const f=JSON.stringify(d[k]);if(firma[k]===f)return false;firma[k]=f;return true});
 cambiados.forEach(render);if(cambiados.length){tabsUI();tablero()}}

function cuenta(e){const n=e.faltan;if(e.pasado)return[tr("Ya pasó"),""];if(n===0)return[tr("Hoy"),"hoy"];if(n===1)return[tr("Mañana"),"pronto"];
 if(idioma==="en"){const w=Math.floor(n/7),r=n%7;return n<7?["In "+n+" days","pronto"]:["In "+w+(w==1?" week":" weeks")+(r?" and "+r+" d":""),""]}
 if(n<7)return["En "+n+" días","pronto"];const w=Math.floor(n/7),r=n%7;return["En "+w+(w==1?" semana":" semanas")+(r?" y "+r+" d":""),""]}

// orden visual: pendientes por prioridad (con el impulso temporal), luego lo hecho/en descanso | display order: pending by priority (plus temporary boost), then done/resting
function lista(k){
 if(k==="eventos")return data[k];
 const P=esPend[k],l=data[k],pend=l.filter(P),rest=l.filter(x=>!P(x)).sort((a,b)=>(a.activa===false)-(b.activa===false));
 l.forEach(x=>x._b=0);
 if(boost&&boost.k===k){const b=boost,idx=pend.findIndex(x=>x.id===b.id),p=(Date.now()-b.t0)/b.dur;
  if(idx<0||p>=1)boost=null;
  else{const[it]=pend.splice(idx,1);pend.splice(Math.round(idx*p),0,it);it._b=1-p;it._m=tr(b.msg)}}
 return pend.concat(rest)}

setInterval(()=>{const b=boost;if(!b||pausa||editing[b.k])return;
 const l=lista(b.k),lis=[...$(b.k).querySelectorAll("li[data-id]")];
 if(!boost||lis.map(x=>x.dataset.id).join()!==l.map(x=>x.id).join()){render(b.k);tabsUI();return}
 const it=l.find(x=>x.id===b.id),li=lis.find(x=>x.dataset.id==b.id);if(it&&li)li.style.setProperty("--b",it._b)},10000);

function formHTML(k,it){it=it||{};const n=data[k].length;let x="";
 const pr=P3.includes(k)?`<label class="sub">${tr("Prioridad (1 = la más alta)")}<input type="number" name="prio" min="1" max="${it.id?n:n+1}" value="${it.prio||n+1}"></label>`:"";
 if(k==="metas")x=`<label class="sub">${tr("Progreso")}: <span class="pv">${it.prog||0}</span>%<input type="range" name="prog" min="0" max="100" step="1" value="${it.prog||0}"></label>`;
 if(k==="rutinas"){const f=it.freq||FREQS[0];
  x=`<select name="freq" aria-label="${tr("Frecuencia")}">${FREQS.map(o=>`<option value="${o}"${f===o?" selected":""}>${tr(o)}</option>`).join("")}</select>
  <div class="dsem" style="display:${f==="Días específicos"?"block":"none"}"><div class="row">${(idioma==="en"?["M","T","W","T","F","S","S"]:["L","M","X","J","V","S","D"]).map((c,i)=>`<label class="dchip"><input type="checkbox" name="dias" value="${i}" aria-label="${nom()[i]}" ${(it.dias||"").split(",").includes(String(i))?"checked":""}><span>${c}</span></label>`).join("")}</div><div class="sub err" hidden>${tr("Elige al menos un día")}</div></div>
  <div class="inter" style="display:${f==="Intercalado"?"block":"none"}"><div class="row">
  <label class="sub">${tr("Días sí")}<input type="number" name="on_days" min="1" max="30" value="${it.on_days||1}"></label>
  <label class="sub">${tr("Días no")}<input type="number" name="off_days" min="1" max="30" value="${it.off_days||1}"></label></div>
  <label class="sub">${tr("Primer día activo")}<input type="date" name="start" value="${it.start||iso()}"></label></div>`}
 if(k==="eventos")x=`<div class="row"><label class="sub">${tr("Fecha")}<input type="date" name="fecha" required value="${it.fecha||iso()}"></label><label class="sub">${tr("Hora")}<input type="time" name="hora" value="${it.hora||""}"></label></div>
  <input type="text" name="lugar" maxlength="80" placeholder="${tr("Lugar (opcional)")}" value="${esc(it.lugar||"")}">
  <input type="text" name="notas" maxlength="160" placeholder="${tr("Notas (opcional)")}" value="${esc(it.notas||"")}">
  <select name="repite" aria-label="${tr("Repetir")}">${REP.map(o=>`<option value="${o}"${it.repite===o?" selected":""}>${tr(o)}</option>`).join("")}</select>`;
 return `<form class="ed" data-k="${k}" data-id="${it.id||""}"><input type="text" name="text" maxlength="120" required placeholder="${tr(k==="eventos"?"¿Qué evento es?":"Escribe aquí…")}" value="${esc(it.text||"")}">${pr}${x}<div class="row"><button class="btn" type="submit">${tr("Guardar")}</button><button class="btn g" type="button" data-act="cancel">${tr("Cancelar")}</button></div></form>`}

const acts=(it,m=true)=>`<div class="acts">${m?`<button class="ib" data-act="up" data-id="${it.id}" aria-label="${tr("Subir prioridad")}" title="${tr("Más prioridad")}">▲</button><button class="ib" data-act="down" data-id="${it.id}" aria-label="${tr("Bajar prioridad")}" title="${tr("Menos prioridad")}">▼</button>`:""}<button class="ib" data-act="edit" data-id="${it.id}" aria-label="${tr("Editar")}">✏️</button><button class="ib" data-act="del" data-id="${it.id}" aria-label="${tr("Borrar")}">🗑️</button></div>`;
const rk=it=>`<span class="rk" title="${tr("Posición de prioridad")}">#${it.prio}</span>`;

function itemHTML(k,it){
 if(editing[k]===it.id)return `<li class="item" data-id="${it.id}">${formHTML(k,it)}</li>`;
 const at=`data-id="${it.id}" style="--b:${it._b||0}" data-m="${esc(it._m||"")}"`,bs=it._b>0?" bst":"";
 if(k==="metas")return `<li class="item${bs}${it.prog>=100?" done":""}" ${at}><div class="top">${rk(it)}<div class="body"><div class="t">${esc(it.text)}</div></div></div><div class="pg"><button class="ib" data-act="prog" data-d="-1" data-id="${it.id}" aria-label="${tr("Restar 1%")}">−</button><div class="bar"><i style="width:${it.prog}%"></i></div><button class="ib" data-act="prog" data-d="1" data-id="${it.id}" aria-label="${tr("Sumar 1%")}">+</button><b>${it.prog}%</b></div>${acts(it)}</li>`;
 if(k==="rutinas")return `<li class="item${bs}${it.hecha?" done":""}${it.activa?"":" off"}" ${at}><div class="top"><input class="chk" type="checkbox" data-act="toggle" data-id="${it.id}" ${it.hecha?"checked":""} ${it.activa?"":"disabled"} aria-label="${tr("Hecha")}">${rk(it)}<div class="body"><div class="t">${esc(it.text)}</div><div class="sub">${esc(freqTxt(it))}${it.activa?"":" · "+tr("descansa")}${it.streak?" · "+tr("racha")+" "+it.streak:""}</div></div></div>${acts(it)}</li>`;
 if(k==="todos")return `<li class="item${bs}${it.done?" done":""}" ${at}><div class="top"><input class="chk" type="checkbox" data-act="toggle" data-id="${it.id}" ${it.done?"checked":""} aria-label="${tr("Completada")}">${rk(it)}<div class="body"><div class="t">${esc(it.text)}</div></div></div>${acts(it)}</li>`;
 const[c,cl]=cuenta(it),[y,m,d]=it.prox.split("-");
 return `<li class="item${it.pasado?" off":""}" data-id="${it.id}"><div class="top"><div class="cal"><b>${+d}</b><span>${mes(m-1)}</span></div><div class="body"><div class="t">${esc(it.text)}</div><div class="sub">${[esc(it.hora),it.lugar?"📍 "+esc(it.lugar):"",it.repite!==REP[0]?"↻ "+esc(tr(it.repite)):""].filter(Boolean).join(" · ")}</div>${it.notas?`<div class="sub">${esc(it.notas)}</div>`:""}<span class="cd ${cl}">${c}</span></div></div>${acts(it,false)}</li>`}

function render(k){
 const el=document.getElementById(k),c=cfg[k],l=lista(k),old={};
 const larga=l.length>40; // con muchos elementos se omite la animación de reacomodo | skip the reorder animation on long lists
 if(!larga)el.querySelectorAll("li[data-id]").forEach(li=>old[li.dataset.id]=li.getBoundingClientRect().top);
 const sc=(el.querySelector(".list")||{}).scrollTop||0;
 let h=`<div class="ph"><span class="ic">${c.icon}</span><h2>${tr(c.title)}</h2><button class="add" data-act="new" aria-label="${tr("Añadir")}: ${tr(c.title)}">+</button></div><ul class="list">`;
 if(editing[k]==="new")h+=`<li class="item">${formHTML(k)}</li>`;
 h+=l.map(i=>itemHTML(k,i)).join("");
 h+="</ul>";
 if(k==="todos"&&l.some(t=>t.done))h+=`<div class="foot"><button class="btn g" data-act="clear">${tr("Borrar completadas")}</button></div>`;
 if(k==="eventos"&&l.some(t=>t.pasado))h+=`<div class="foot"><button class="btn g" data-act="clearev">${tr("Borrar pasados")}</button></div>`;
 const fa=editing[k]!=null&&el.querySelector("form");let g=null;
 if(fa)g={id:fa.dataset.id,v:[...fa.elements].map(x=>x.type==="checkbox"?x.checked:x.value),foco:[...fa.elements].indexOf(document.activeElement)};
 el.innerHTML=h;
 const ul=el.querySelector(".list");ul.classList.toggle("larga",larga);ul.scrollTop=sc;
 ul.querySelectorAll("li[data-id]").forEach(li=>{const o=old[li.dataset.id];if(o==null||!li.animate)return;
  const dy=o-li.getBoundingClientRect().top;if(Math.abs(dy)>1)li.animate([{transform:`translateY(${dy}px)`},{transform:"none"}],{duration:700,easing:"cubic-bezier(.2,.8,.2,1)"})});
 const fn=editing[k]!=null&&el.querySelector("form");
 if(fn&&g&&fn.dataset.id===g.id){ // devolver lo escrito al formulario | restore what was being typed
  [...fn.elements].forEach((x,i)=>{if(x.type==="checkbox")x.checked=g.v[i];else if(x.tagName!=="BUTTON")x.value=g.v[i];if(x.name==="freq"||x.name==="prog")x.dispatchEvent(new Event(x.name==="freq"?"change":"input",{bubbles:true}))});
  if(g.foco>=0)fn.elements[g.foco].focus()}
 else if(fn)fn.elements[0].focus()}
const renderAll=()=>{K.forEach(k=>delete firma[k]);K.forEach(render);tabsUI();tablero()};

document.addEventListener("click",async e=>{
 const b=e.target.closest("[data-act]");if(!b||!b.closest(".panel"))return;
 const k=b.closest(".panel").id,id=+b.dataset.id,a=b.dataset.act;
 if(a==="new"){editing[k]="new";render(k)}
 else if(a==="cancel"){editing[k]=null;render(k)}
 else if(a==="edit"){editing[k]=id;render(k)}
 else if(a==="del"){
  if(b.dataset.sure!=="1"){b.dataset.sure="1";b.textContent=tr("¿Borrar?");setTimeout(()=>{b.dataset.sure="0";b.textContent="🗑️"},2500);return}
  await call("borrar",k,id)}
 else if(a==="toggle")await call("alternar",k,id);
 else if(a==="prog")await call("ajustar",id,+b.dataset.d*(e.shiftKey?10:1));
 else if(a==="up"||a==="down"){const it=data[k].find(x=>x.id===id),P=esPend[k],g=data[k].filter(x=>P(x)===P(it)),j=g.indexOf(it)+(a==="up"?-1:1);if(g[j])await call("colocar",k,id,g[j].prio)}
 else if(a==="clear")await call("limpiar");
 else if(a==="clearev")await call("limpiar_eventos")});
let enviando=false; // evita guardar dos veces con doble clic | prevents double saving on double click
document.addEventListener("submit",async e=>{e.preventDefault();if(e.target.id==="lkf"||!e.target.dataset.k||enviando)return;
 const f=e.target,k=f.dataset.k,fd=new FormData(f),o=Object.fromEntries(fd);o.dias=fd.getAll("dias").join(",");
 if(!o.text.trim()){msg("Escribe algo antes de guardar");return}
 if(o.freq==="Días específicos"&&!o.dias){f.querySelector(".err").hidden=false;return}
 if(f.dataset.id)o.id=+f.dataset.id;
 editing[k]=null;delete firma[k];enviando=true;try{await call("guardar",k,o)}finally{enviando=false}});
document.addEventListener("input",e=>{if(e.target.name==="prog")e.target.parentElement.querySelector(".pv").textContent=e.target.value});
document.addEventListener("change",e=>{if(e.target.name==="freq"){const f=e.target.closest("form"),v=e.target.value;f.querySelector(".inter").style.display=v==="Intercalado"?"block":"none";f.querySelector(".dsem").style.display=v==="Días específicos"?"block":"none"}});
document.addEventListener("keydown",e=>{if(e.key!=="Escape")return;
 if(!$("dlg").hidden){$("dlg").querySelector("[data-x]").click();return} // primero el diálogo | dialog first
 if(!$("pers").hidden){$("pers").hidden=true;return} // luego el menú | then the menu
 K.forEach(k=>editing[k]=null);renderAll()});

const $=id=>document.getElementById(id);
const MSG={ // un mensaje claro para cada tipo de problema | a clear message for each problem
 sin_url:"Esta copia no sabe dónde buscar. Instala la versión publicada en GitHub.",
 sin_internet:"📡 No hay conexión a internet. Revisa tu Wi-Fi o cable.",
 sin_github:"Hay internet, pero no se pudo llegar a GitHub.",
 lento:"⏳ La conexión tardó demasiado. Inténtalo de nuevo.",
 servidor:"GitHub respondió con un error. Inténtalo más tarde.",
 sin_publicacion:"Todavía no hay ninguna versión publicada.",
 certificado:"No se pudo crear una conexión segura. Corrige la fecha y hora de tu PC y vuelve a buscar.",
 archivo:"La información de la actualización está incompleta o dañada.",
 hash:"⚠️ La descarga no pasó la verificación de seguridad y se canceló.",
 disco:"No se pudo guardar la descarga. Revisa el espacio en disco.",
 no_instalado:"Solo funciona en el programa instalado.",
 error:"Algo falló al actualizar."};
async function upd(silencioso){if(ocupado)return;
 if(!silencioso){ocupado="Buscando actualización…";persUI()}
 let r;try{r=await window.pywebview.api.buscar_actualizacion()}catch(e){r={estado:"error"}}
 ocupado="";updNueva=r.estado==="nueva";
 updTxt=r.estado==="al_dia"?"✅ Estás al día":updNueva?tr("🎉 Hay una versión nueva: ")+r.version:(MSG[r.estado]||MSG.error);
 if(updNueva)msg(tr(updTxt)+tr(". Ábrela en ☰ → Actualizaciones"));if(!$("pers").hidden)persUI()}
async function instalarUpd(){if(ocupado)return;ocupado="Descargando e instalando… no cierres el programa";persUI();
 let x;try{x=await window.pywebview.api.actualizar()}catch(e){x={estado:"error"}}
 ocupado="";if(x&&x.estado!=="ok"){updTxt=MSG[x.estado]||MSG.error;persUI()}}
async function respaldar(){const v=await pedir("Respaldo cifrado",[["k","Llave"],["k2","Repetir llave"]],"Elige una llave de al menos 8 caracteres o genera una y guárdala. Sin la llave NO se puede recuperar el respaldo.",true);
 if(!v)return;if(v.k!==v.k2){msg("Las llaves no coinciden");return}
 const r=await window.pywebview.api.respaldar(v.k);
 msg({ok:"Respaldo cifrado guardado",corta:"La llave debe tener al menos 8 caracteres",sin_cripto:"Falta el módulo de cifrado",error:"No se pudo guardar"}[r&&r.estado]||"")};
async function restaurar(){const v=await pedir("Restaurar respaldo",[["k","Llave del respaldo"]],"Esto reemplazará tus datos actuales.");
 if(!v)return;const r=await window.pywebview.api.restaurar(v.k);
 msg({ok:"Datos restaurados",clave:"Llave incorrecta o archivo dañado",sin_cripto:"Falta el módulo de cifrado",error:"No se pudo restaurar"}[r&&r.estado]||"");
 if(r&&r.estado==="ok"){await cfgInit();window.pywebview.api.ventana_color(tema.win,tema.txt);await cargar();await cargarFondo();renderAll()}};
// ---- sorpresas aleatorias (como la música de Minecraft) ---- | random surprises (like Minecraft music)
const FRASES=["✨ ¿Y si empiezas por esto?","🎲 Quizá hoy toca esto","🌙 Un empujoncito: mira esto","⭐ Coincidencia: esto te esperaba","🍀 Prueba con esto ahora"];
const rnd=(a,b)=>a+Math.random()*(b-a);
function sorpresa(){
 const c=[];P3.forEach(k=>data[k].filter(esPend[k]).forEach(x=>c.push({k,id:x.id})));
 const mismo=(a,b)=>a&&a.k===b.k&&a.id===b.id,pool=c.filter(x=>!mismo(ultimo,x)),f=pool.length?pool:c,s=f[Math.floor(Math.random()*f.length)];
 if(!s)return;
 ultimo=s;const ant=boost&&boost.k;
 boost={...s,t0:Date.now(),dur:rnd(...DECAY_MIN)*60000,msg:FRASES[Math.floor(Math.random()*FRASES.length)]};
 if(!editing[s.k])render(s.k);
 if(ant&&ant!==s.k&&!editing[ant])render(ant);
 tabsUI()}
function programar(){setTimeout(()=>{if(!pausa)sorpresa();programar()},rnd(ESPERA_MIN,ESPERA_MAX)*60000)}
function pausar(v){pausa=v;if(v)window.pywebview.api.bloqueo_estado().then(e=>{if(e.bloqueada)entrar()});else entrar()}
document.addEventListener("visibilitychange",()=>pausar(document.hidden));

// ---- ficheros (pantalla pequeña) y tablero tipo aeropuerto ---- | tabs (small screen) and airport-style board
const compacto=()=>matchMedia("(max-width:700px)").matches;
const ETQ={metas:"Metas",rutinas:"Rutinas",todos:"Cosas por hacer",eventos:"Eventos"};
function tabsUI(){
 $("tabs").innerHTML=K.map(k=>`<button class="tab${k===tab?" on":""}${boost&&boost.k===k&&k!==tab?" dot":""}" data-tab="${k}">${tr(ETQ[k])}</button>`).join("");
 K.forEach(k=>$(k).classList.toggle("act",k===tab))}
$("tabs").onclick=e=>{const b=e.target.closest("[data-tab]");if(b){tab=b.dataset.tab;bi=0;tabsUI();tablero(true)}};
matchMedia("(max-width:700px)").addEventListener("change",()=>tablero(true));
function estado(k,it){
 if(k==="metas")return [it.prog+"%",it.prog>=100?"ok":""];
 if(k==="rutinas")return it.hecha?["✓ Hecha","ok"]:it.activa?["Te toca","go"]:["Descanso","mut"];
 if(k==="todos"){if(it.done)return ["✓ Lista","ok"];
  const i=data.todos.filter(x=>!x.done).findIndex(x=>x.id===it.id); // lugar entre las pendientes | position among pending items
  return i===0?["Empieza aquí","go"]:i===1?["Después",""]:["Más tarde","mut"]}
 return it.pasado?["✓ Pasó","ok"]:it.faltan===0?["Hoy","go"]:it.faltan===1?["Mañana",""]:[idioma==="en"?"In "+it.faltan+" days":"En "+it.faltan+" días",""]}
let pasada=0; // cuánto tarda en recorrerse el texto más largo (milisegundos) | time to scroll the longest text (ms)
function cinta(el){let max=0;el.querySelectorAll(".fr i").forEach(t=>{
  const sobra=t.offsetWidth-t.parentElement.clientWidth;if(sobra<=0)return;
  const ms=3000+sobra*25,pausaFin=1500/ms;max=Math.max(max,ms); // se detiene 1.5 s al inicio y al final | pauses 1.5 s at both ends
  t.animate([{transform:"translateX(0)"},{transform:"translateX(0)",offset:pausaFin},{transform:`translateX(${-sobra}px)`,offset:1-pausaFin},{transform:`translateX(${-sobra}px)`}],{duration:ms,iterations:Infinity})});
 return max}
let tRes;window.addEventListener("resize",()=>{clearTimeout(tRes);tRes=setTimeout(()=>tablero(),200)});
function tablero(anim){
 const el=$("tablero");if(!compacto()||pausa){el.innerHTML="";return}
 const l=lista(tab),n=l.length;
 el.innerHTML=Array.from({length:4},(_,j)=>{if(j>=n)return `<div class="fr"></div>`;const it=l[(bi+j)%n],[s,c]=estado(tab,it);return `<div class="fr"><b class="${c}">${tr(s)}</b><span><i>${esc(it.text)}</i></span></div>`}).join("");pasada=cinta(el);
 if(anim)[...el.children].forEach((f,j)=>f.animate([{transform:"rotateX(-90deg)",opacity:0},{transform:"none",opacity:1}],{duration:380,delay:j*90,easing:"ease-out",fill:"backwards"}))}
function tickTablero(){setTimeout(()=>{if(!pausa&&compacto()&&data[tab].length>4){bi=(bi+1+Math.floor(Math.random()*2))%data[tab].length;tablero(true)}tickTablero()},Math.max(rnd(3000,6000),pasada))}

// ---- personalización ---- | customization
const TEMAS={
 noche:{bg1:"#0d1033",bg2:"#3a2272",panel:"#141232",pa:78,line:"#8b6cff",txt:"#eceaff",acc:"#8b6cff",nav:"#1b1748",win:"#0d1033",rad:26,fs:100,decor:true},
 bosque:{bg1:"#07200f",bg2:"#1d4d2b",panel:"#0c2616",pa:80,line:"#4cc38a",txt:"#e8fff0",acc:"#2fa86b",nav:"#0f3320",win:"#07200f",rad:22,fs:100,decor:true},
 atardecer:{bg1:"#2b0f3a",bg2:"#a8431f",panel:"#2a1230",pa:76,line:"#ff9d5c",txt:"#fff1e6",acc:"#e8683a",nav:"#3b1740",win:"#2b0f3a",rad:26,fs:100,decor:true},
 oceano:{bg1:"#03152e",bg2:"#0d5c8c",panel:"#06223f",pa:78,line:"#4cb6ff",txt:"#e8f6ff",acc:"#1f8fd6",nav:"#082a4d",win:"#03152e",rad:26,fs:100,decor:true},
 carbon:{bg1:"#0e0e10",bg2:"#1c1c22",panel:"#18181c",pa:90,line:"#55555f",txt:"#f0f0f2",acc:"#6b7cff",nav:"#222228",win:"#0e0e10",rad:14,fs:100,decor:false}};
const MODOS={cubrir:"Cubrir pantalla",ajustar:"Ajustar completa",mosaico:"Mosaico",centrar:"Tamaño original"};
const CAMPOS=[["bg1","Fondo (arriba)","color"],["bg2","Fondo (abajo)","color"],["panel","Recuadros","color"],["pa","Transparencia de recuadros","range",30,100],["line","Borde de recuadros","color"],["txt","Texto","color"],["acc","Botones y acentos","color"],["nav","Barras de navegación","color"],["win","Barra y borde de la ventana","color"],["rad","Esquinas","range",4,36],["fs","Tamaño del texto","range",80,130],["decor","Luna y estrellas","check"]];
const CFONDO=[["bmodo","Ajuste","select"],["bzoom","Zoom (%)","range",100,300],["bgx","Posición horizontal","range",0,100],["bgy","Posición vertical","range",0,100],["bvelo","Oscurecer (para leer mejor)","range",0,90],["bblur","Desenfoque","range",0,20],["bbri","Brillo","range",50,150],["bsat","Saturación (0 = blanco y negro)","range",0,200]];
const BG0={bmodo:"cubrir",bzoom:100,bgx:50,bgy:50,bvelo:35,bblur:0,bbri:100,bsat:100},pickB=o=>Object.fromEntries(Object.keys(BG0).map(k=>[k,o[k]]));
let tema={...TEMAS.noche,...BG0},cerrarBandeja=false,hayBandeja=false,fondoURL="",fondoAp="",bloqueoActivo=false,instalado=false,verActual="",ocupado="";
const hexA=(h,a)=>{const n=parseInt(h.slice(1),16);return `rgba(${n>>16},${n>>8&255},${n&255},${a})`};
function aplicar(t){const s=document.documentElement.style,v=(k,x)=>s.setProperty(k,x);
 v("--bg1",t.bg1);v("--bg2",t.bg2);v("--panel",hexA(t.panel,t.pa/100));v("--ps",t.panel);v("--line",t.line);v("--txt",t.txt);v("--acc",t.acc);v("--nav",t.nav);v("--rad",t.rad+"px");v("--fs",t.fs/100);
 if(t.decor)s.removeProperty("--stars");else v("--stars","none");aplicarFondo()}
async function guardarTema(){const a=window.pywebview.api;await a.guardar_config(JSON.stringify(tema),cerrarBandeja);a.ventana_color(tema.win,tema.txt)}
const campoHTML=([k,l,t,a,b])=>`<label class="pf"><span>${tr(l)}</span>${t==="check"?`<input type="checkbox" data-c="${k}" ${tema[k]?"checked":""}>`:t==="select"?`<select data-c="${k}">${Object.entries(MODOS).map(([v,n])=>`<option value="${v}"${tema[k]===v?" selected":""}>${tr(n)}</option>`).join("")}</select>`:`<input type="${t}" data-c="${k}" value="${tema[k]}" ${t==="range"?`min="${a}" max="${b}"`:""}>`}</label>`;
const SECS={apariencia:"🎨 Apariencia",fondo:"🖼️ Fondo",seguridad:"🔒 Seguridad",respaldo:"💾 Respaldo",nube:"☁️ Sincronizar",general:"⚙️ General",actualizaciones:"🔄 Actualizaciones"};
let sec="apariencia",updTxt="",updNueva=false;
const btn=(a,t,c="g")=>`<button class="btn ${c}" ${a}>${tr(t)}</button>`;
function cuerpo(){ // contenido de la sección abierta del menú | content of the open menu section
 if(sec==="nube")return cuerpoNube();
 if(sec==="apariencia")return `<div class="row">${Object.keys(TEMAS).map(n=>btn(`data-pre="${n}"`,{noche:"Noche",bosque:"Bosque",atardecer:"Atardecer",oceano:"Océano",carbon:"Carbón"}[n])).join("")}</div>${CAMPOS.map(campoHTML).join("")}<div class="row">${btn('data-pre="reset"',"Restablecer")}</div>`;
 if(sec==="fondo")return `<div class="row">${btn('data-fb="elegir"',"Elegir imagen…")}${fondoURL?btn('data-fb="quitar"',"Quitar"):""}</div>${fondoURL?CFONDO.map(campoHTML).join(""):""}`;
 if(sec==="seguridad")return `<p class="sub">${tr("Contraseña para abrir el programa.")}</p><div class="row">${bloqueoActivo?btn('data-seg="cambiar"',"Cambiar contraseña")+btn('data-seg="quitar"',"Quitar"):btn('data-seg="poner"',"Poner contraseña")}</div>`;
 if(sec==="respaldo")return `<p class="sub">${tr("Guarda o recupera todos tus datos en un archivo cifrado (.moorg).")}</p><div class="row">${btn('data-acc="respaldar"',"Respaldar")}${btn('data-acc="restaurar"',"Restaurar")}</div>`;
 if(sec==="general")return `<label class="pf"><span>Idioma | Language</span><select id="idm"><option value="es">Español</option><option value="en"${idioma==="en"?" selected":""}>English</option></select></label>${hayBandeja?`<label class="pf"><span>${tr("Al cerrar con la X")}</span><select id="cb"><option value="0">${tr("Salir del programa")}</option><option value="1"${cerrarBandeja?" selected":""}>${tr("Seguir en la bandeja")}</option></select></label>`:""}<p class="sub">${tr("Minimizar deja el programa en la barra de tareas.")}</p>${instalado?`<div class="row">${btn('data-mant="desinstalar"',"Desinstalar Mi Organizador")}</div>`:""}`;
 if(ocupado)return `<div class="giro" role="status" aria-label="Espera"></div><p class="sub" style="text-align:center">${tr(ocupado)}</p>`;
 return `<p class="sub">${tr("Versión instalada: ")}${verActual}</p><p>${tr(updTxt||"Aún no se ha comprobado.")}</p><div class="row">${updNueva?btn('data-acc="instalar"',"Actualizar ahora",""):btn('data-acc="buscar"',"Buscar actualizaciones")}</div>`}
let secAnterior="";
function persUI(){const c0=$("pers").querySelector(".cont"),y=c0&&secAnterior===sec?c0.scrollTop:0;secAnterior=sec;$("pers").innerHTML=`<div class="card menu" role="dialog" aria-label="Menú"><nav>${Object.entries(SECS).map(([k,n])=>`<button class="mi${k===sec?" on":""}" data-sec="${k}">${tr(n)}</button>`).join("")}</nav><section><h3>${tr(SECS[sec])}</h3><div class="cont">${cuerpo()}</div><div class="fin">${btn('id="pcl"',"Cerrar","")}</div></section></div>`;$("pers").querySelector(".cont").scrollTop=y}
$("pers").addEventListener("input",e=>{const k=e.target.dataset.c;if(!k)return;const t=e.target.type;tema[k]=t==="checkbox"?e.target.checked:t==="range"?+e.target.value:e.target.value;aplicar(tema)});
$("pers").addEventListener("change",e=>{if(e.target.id==="cb")cerrarBandeja=e.target.value==="1";guardarTema()});
let pulsoFuera=false; // ¿el clic empezó fuera del menú? | did the click start outside?
$("pers").addEventListener("pointerdown",e=>pulsoFuera=e.target.id==="pers");
$("pers").addEventListener("click",async e=>{const d=e.target.dataset,a=window.pywebview.api;
 if(d.sec){sec=d.sec;persUI()}
 else if(d.acc){if(d.acc==="respaldar")await respaldar();else if(d.acc==="restaurar")await restaurar();else if(d.acc==="buscar")await upd();else await instalarUpd()}
 else if(d.pre){tema=d.pre==="reset"?{...TEMAS.noche,...BG0}:{...TEMAS[d.pre],...pickB(tema)};aplicar(tema);persUI();guardarTema()}
 else if(d.fb==="elegir"){const r=await a.elegir_fondo();if(r&&r.estado==="ok"){fondoURL=r.url;aplicar(tema);persUI()}else msg({grande:"La imagen es demasiado grande",error:"No se pudo leer la imagen"}[r&&r.estado]||"")}
 else if(d.fb==="quitar"){await a.quitar_fondo();fondoURL="";aplicar(tema);persUI()}
 else if(d.mant){const b=e.target;if(b.dataset.sure!=="1"){b.dataset.sure="1";b.textContent=tr("¿Seguro? Pulsa otra vez");setTimeout(()=>{b.dataset.sure="0";b.textContent=tr("Desinstalar Mi Organizador")},3000);return}
  const r=await a.desinstalar();msg({no_instalado:"Solo disponible en el programa instalado",sin_desinstalador:"No se encontró el desinstalador"}[r&&r.estado]||"")}
 else if(d.nube)await accionNube(d.nube);
 else if(d.seg)await seguridad(d.seg);
 else if((e.target.id==="pers"&&pulsoFuera)||e.target.id==="pcl")$("pers").hidden=true});
$("menu").onclick=()=>{persUI();$("pers").hidden=false};
async function cfgInit(){const c=await window.pywebview.api.config();bloqueoActivo=(await window.pywebview.api.bloqueo_estado()).activo;tema={...TEMAS.noche,...BG0,...c.tema};cerrarBandeja=c.cerrar_bandeja;hayBandeja=c.bandeja;instalado=c.instalado;verActual=c.version;idioma=c.idioma;textosFijos();aplicar(tema)}
let tAviso;
const msg=t=>{if(!t)return;const a=$("aviso");a.textContent=tr(t);a.classList.add("ver");clearTimeout(tAviso);tAviso=setTimeout(()=>a.classList.remove("ver"),4000)};
window.addEventListener("unhandledrejection",()=>msg("Algo falló. Inténtalo de nuevo."));
let diaCargado=iso(); // si cambia el día con el programa abierto, se recargan las rutinas | reload routines if the date changes while open
setInterval(()=>{if(iso()!==diaCargado&&!pausa){diaCargado=iso();cargar()}},60000);
function aplicarFondo(){const f=$("fondo"),t=tema,st=f.style;
 if(!fondoURL){st.display="none";if(fondoAp){st.backgroundImage="none";fondoAp=""}return}
 if(fondoAp!==fondoURL){st.backgroundImage=`url("${fondoURL}")`;fondoAp=fondoURL}
 const m=t.bmodo;st.display="block";
 st.backgroundSize=m==="cubrir"?"cover":m==="ajustar"?"contain":"auto";
 st.backgroundRepeat=m==="mosaico"?"repeat":"no-repeat";
 st.backgroundPosition=`${t.bgx}% ${t.bgy}%`;st.transformOrigin=`${t.bgx}% ${t.bgy}%`;
 st.transform=t.bzoom>100?`scale(${t.bzoom/100})`:"none";
 st.filter=t.bblur||t.bbri!==100||t.bsat!==100?`blur(${t.bblur}px) brightness(${t.bbri}%) saturate(${t.bsat}%)`:"none";
 st.setProperty("--velo",`rgba(0,0,0,${t.bvelo/100})`)}
async function cargarFondo(){fondoURL=(await window.pywebview.api.fondo())||"";aplicarFondo()}
async function entrar(){const e=await window.pywebview.api.bloqueo_estado();bloqueoActivo=e.activo;$("lock").hidden=!e.bloqueada;
 if(e.bloqueada){$("pers").hidden=true;$("dlg").hidden=true;K.forEach(k=>editing[k]=null);data={metas:[],rutinas:[],todos:[],eventos:[]};fondoURL="";aplicarFondo();renderAll();$("lk").focus();return}
 await cargar();if(!fondoURL)await cargarFondo()}
$("lkf").onsubmit=async e=>{e.preventDefault();const ok=await window.pywebview.api.desbloquear($("lk").value);$("lk").value="";$("lkm").textContent=ok?"":tr("Contraseña incorrecta");if(ok)entrar()};
function pedir(tit,campos,nota,gen){return new Promise(res=>{const d=$("dlg");
 d.innerHTML=`<form class="card" role="dialog" aria-label="${tr(tit)}"><h3>${tr(tit)}</h3>${nota?`<div class="sub">${tr(nota)}</div>`:""}${campos.map(([n,l])=>`<label class="pf"><span>${tr(l)}</span><input type="password" name="${n}" autocomplete="off" required></label>`).join("")}${gen?`<button class="btn g" type="button" data-g>${tr("🎲 Generar llave segura")}</button>`:""}<div class="row"><button class="btn g" type="button" data-x>${tr("Cancelar")}</button><button class="btn">${tr("Aceptar")}</button></div></form>`;
 d.hidden=false;const f=d.firstChild;f.elements[0].focus();
 f.onsubmit=e=>{e.preventDefault();const o=Object.fromEntries(new FormData(f));d.hidden=true;d.innerHTML="";res(o)};
 f.querySelector("[data-x]").onclick=()=>{d.hidden=true;d.innerHTML="";res(null)};
 const g=f.querySelector("[data-g]");if(g)g.onclick=async()=>{const k=await window.pywebview.api.generar_llave();f.querySelectorAll("input").forEach(i=>{i.type="text";i.value=k})}})}
async function seguridad(op){const a=window.pywebview.api;let v,r;
 if(op==="quitar"){v=await pedir("Quitar contraseña",[["c","Contraseña actual"]]);if(!v)return;r=await a.quitar_clave(v.c)}
 else{v=await pedir(op==="poner"?"Contraseña al abrir":"Cambiar contraseña",(op==="poner"?[]:[["c","Actual"]]).concat([["n","Nueva (mín. 6)"],["n2","Repetir"]]));if(!v)return;
  if(v.n!==v.n2){msg("Las contraseñas no coinciden");return}r=await a.poner_clave(v.c||"",v.n)}
 msg({ok:"Listo",mala:"Contraseña incorrecta",corta:"Mínimo 6 caracteres",error:"No disponible"}[r.estado]||"");
 bloqueoActivo=(await a.bloqueo_estado()).activo;persUI()}
// ---- sincronizar con Google | Google sync ----
let nube={disponible:false,correo:"",ultima:""},nubeOcupado="",nubeAviso="",tSync;
const ENTRANDO="Termina de iniciar sesión en tu navegador…";
const NMSG={sin_internet:"Sin conexión. Se sincronizará más tarde.",sin_sesion:"La sesión de Google terminó. Inicia sesión otra vez.",sin_permiso:"Faltó marcar el permiso de Google Drive. Inténtalo de nuevo.",error:"No se pudo sincronizar. Inténtalo más tarde."};
function cuerpoNube(){
 if(!nube.disponible)return `<p class="sub">${tr("Esta versión todavía no tiene configurado Google.")}</p>`;
 if(nubeOcupado)return `<div class="giro" role="status"></div><p class="sub" style="text-align:center">${tr(nubeOcupado)}</p>${nubeOcupado===ENTRANDO?`<div class="row">${btn('data-nube="cancelar"',"Cancelar")}</div>`:""}`;
 if(!nube.correo)return `<p class="sub">${tr("Tus metas, rutinas, tareas y eventos se guardan en una carpeta privada de tu Google Drive.")}</p><p>${tr(nubeAviso)}</p><div class="row">${btn('data-nube="entrar"',"Iniciar sesión con Google","")}</div>`;
 return `<p>${esc(nube.correo)}</p><p class="sub">${tr("Última sincronización: ")}${esc(nube.ultima||"—")}</p><p>${tr(nubeAviso)}</p><div class="row">${btn('data-nube="ahora"',"Sincronizar ahora","")}${btn('data-nube="salir"',"Cerrar sesión")}</div>`}
const repinta=()=>{if(!$("pers").hidden&&sec==="nube")persUI()};
async function sincronizar(){if(!nube.correo||nubeOcupado)return;nubeOcupado="Sincronizando…";repinta();
 let r;try{r=await window.pywebview.api.sincronizar()}catch(e){r={estado:"error"}}
 nubeOcupado="";if(r){nubeAviso=NMSG[r.estado]||"";if(r.cambios)await cargar()}
 nube=await window.pywebview.api.nube_estado();repinta()}
async function accionNube(x){const a=window.pywebview.api;
 if(x==="ahora")return sincronizar();
 if(x==="cancelar"){await a.nube_cancelar();return}
 if(x==="salir")await a.nube_salir();
 if(x==="entrar"){nubeOcupado=ENTRANDO;nubeAviso="";repinta();const r=await a.nube_entrar();nubeOcupado="";nubeAviso=r?NMSG[r.estado]||"":""}
 nube=await a.nube_estado();repinta();if(x==="entrar")await sincronizar()}
function pronto(){clearTimeout(tSync);tSync=setTimeout(sincronizar,15000)} // 15 s después del último cambio | after last change
setInterval(()=>{if(!pausa)sincronizar()},300000); // y cada 5 minutos | and every 5 minutes
async function iniciarNube(){nube=await window.pywebview.api.nube_estado();await sincronizar()}
function textosFijos(){ // textos que no se redibujan solos | texts that are not re-rendered
 document.documentElement.lang=idioma;$("lk").placeholder=tr("Contraseña");$("lkf").querySelector("button").textContent=tr("Entrar");$("menu").title=tr("Menú")}
$("pers").addEventListener("change",async e=>{if(e.target.id!=="idm")return;idioma=e.target.value;await window.pywebview.api.guardar_idioma(idioma);textosFijos();renderAll();persUI()});
window.addEventListener("pywebviewready",async()=>{await cfgInit();await entrar();upd(true);programar();tickTablero();iniciarNube()});
</script></body></html>"""


if __name__ == "__main__":
    if ARGS_MEMORIA:
        os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", ARGS_MEMORIA)
    evento = instancia_unica()
    if evento is None:
        sys.exit(0)
    api = Api()
    win = webview.create_window("Mi Organizador", html=HTML, js_api=api, width=1500, height=820, min_size=(360, 480),
                                background_color=api.tema_actual().get("win", "#0d1033"))
    webview.start(despues, (win, api, evento))
