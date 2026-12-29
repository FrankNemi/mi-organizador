"""Crea MiOrganizador.exe, el instalador y version.json. | Builds the app, the installer and version.json.
Lo usan construir_instalador.bat (en tu PC) y GitHub (al publicar una versión). | Used by the .bat (your PC) and GitHub (on release).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def preparar(codigo, version, repo):
    """Escribe la versión y el repositorio dentro de una copia del programa. | Writes version and repo into a copy of the app."""
    codigo = re.sub(r'^VERSION = ".*?"', f'VERSION = "{version}"', codigo, count=1, flags=re.M)
    return re.sub(r'^REPO = ".*?"', f'REPO = "{repo}"', codigo, count=1, flags=re.M)


def buscar_inno():
    """Busca ISCC.exe, el compilador de Inno Setup (versión 7 o 6). | Finds the Inno Setup compiler."""
    bases = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
             os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")]
    for base in filter(None, bases):
        for carpeta in ("Inno Setup 7", "Inno Setup 6"):
            ruta = Path(base, carpeta, "ISCC.exe")
            if ruta.exists():
                return str(ruta)
    return shutil.which("iscc")


def main():
    codigo = (RAIZ / "mi_organizador.py").read_text(encoding="utf-8")
    etiqueta = os.environ.get("GITHUB_REF_NAME", "")  # la etiqueta que subiste, por ejemplo v1.0.0-beta.4 | the tag you pushed
    if re.fullmatch(r"v\d+\.\d+\.\d+(-beta\.\d+)?", etiqueta):
        version = etiqueta[1:]
    else:
        version = re.search(r'^VERSION = "(.*?)"', codigo, re.M).group(1)
    repo = os.environ.get("GITHUB_REPOSITORY") or re.search(r'^REPO = "(.*?)"', codigo, re.M).group(1)

    fuente = RAIZ / "build" / "fuente" / "mi_organizador.py"
    fuente.parent.mkdir(parents=True, exist_ok=True)
    fuente.write_text(preparar(codigo, version, repo), encoding="utf-8")

    orden = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
             "--name", "MiOrganizador", "--hidden-import", "pystray._win32", "--paths", str(RAIZ),
             "--exclude-module", "tkinter", "--exclude-module", "unittest"]
    icono = RAIZ / "icono.ico"
    if icono.exists():
        orden += ["--icon", str(icono), "--add-data", f"{icono}{os.pathsep}."]
    # Datos de Google: vienen del secreto de GitHub o de tu archivo local (nunca se suben al repositorio)
    # Google client: from the GitHub secret or your local file (never committed)
    google = RAIZ / "google_cliente.json"
    if os.environ.get("GOOGLE_CLIENT_JSON"):
        google = fuente.parent / "google_cliente.json"
        google.write_text(os.environ["GOOGLE_CLIENT_JSON"], encoding="utf-8")
    if google.exists():
        orden += ["--add-data", f"{google}{os.pathsep}."]
    else:
        print("AVISO: sin google_cliente.json; la sincronización quedará desactivada.")
    subprocess.run(orden + [str(fuente)], cwd=RAIZ, check=True)

    inno = buscar_inno()
    if not inno:
        sys.exit("Falta Inno Setup (jrsoftware.org). El programa quedó en dist\\MiOrganizador.")
    subprocess.run([inno, f"/DVersion={version}", "instalador.iss"], cwd=RAIZ, check=True)

    instalador = RAIZ / "Output" / "Instalar_MiOrganizador.exe"
    if repo:  # archivo que el programa lee para saber si hay una versión nueva | the app reads this to detect updates
        datos = {"version": version,
                 "url": f"https://github.com/{repo}/releases/download/v{version}/{instalador.name}",
                 "sha256": hashlib.sha256(instalador.read_bytes()).hexdigest()}
        (RAIZ / "Output" / "version.json").write_text(json.dumps(datos), encoding="utf-8")
    print("LISTO:", instalador)


if __name__ == "__main__":
    main()
