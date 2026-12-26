# Mi Organizador

Programa de escritorio para Windows: metas, rutinas, cosas por hacer y eventos.

- **Instalar:** descarga `Instalar_MiOrganizador.exe` en la sección *Releases*.
- **Compilar en tu PC:** ejecuta `construir_instalador.bat` (necesita Python e Inno Setup).
- **Tus datos:** se guardan en `%APPDATA%\MiOrganizador`, nunca en este repositorio.

## Publicar una versión nueva

1. Anota los cambios en `CHANGELOG.md`.
2. `git add -A` y `git commit -m "fix: lo que arreglaste"`
3. `git push origin main`
4. `git tag -a v1.6.1 -m "v1.6.1"` y `git push origin v1.6.1`

**Número de versión (MAYOR.MENOR.PARCHE):** PARCHE arregla errores, MENOR agrega funciones, MAYOR cambia algo incompatible.

**Inicio de cada commit:** `feat:` función nueva, `fix:` arreglo, `perf:` rendimiento, `docs:` documentación.
