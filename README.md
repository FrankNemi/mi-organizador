# Mi Organizador

**ES:** Programa de escritorio para Windows: metas, rutinas, cosas por hacer y eventos. En español e inglés.
**EN:** Windows desktop app: goals, routines, to-dos and events. In Spanish and English.

- **Instalar | Install:** [Releases](../../releases) → `Instalar_MiOrganizador.exe`
- **Compilar | Build:** `construir_instalador.bat` (Python + Inno Setup)
- **Cómo funciona:** [docs/ARQUITECTURA.es.md](docs/ARQUITECTURA.es.md) · **How it works:** [docs/ARCHITECTURE.en.md](docs/ARCHITECTURE.en.md)
- **Tus datos | Your data:** `%APPDATA%\MiOrganizador` (nunca se suben | never uploaded)

## Publicar una versión | Release a version

```
git add -A
git commit -m "fix: lo que cambiaste | what you changed"
git push origin main
git tag -a v1.0.0-beta.5 -m "v1.0.0-beta.5"
git push origin v1.0.0-beta.5
```

**ES:** `feat:` función nueva, `fix:` arreglo, `perf:` rendimiento, `docs:` documentación.
**EN:** `feat:` new feature, `fix:` bug fix, `perf:` performance, `docs:` documentation.
