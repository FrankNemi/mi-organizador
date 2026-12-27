# How Mi Organizador works

[Versión en español](ARQUITECTURA.es.md)

## Program map

```mermaid
flowchart LR
  U((You)) -->|click| JS
  subgraph app["mi_organizador.py"]
    JS["UI: HTML + CSS + JavaScript"] -->|window.pywebview.api| API["Python: Api class"]
    API --> DB[("SQLite: datos.db")]
    API -->|data| JS
  end
  API --> W["Windows: tray, single instance, title bar color"]
  API --> C["Encrypted backup .moorg"]
  API -->|HTTPS| GH["GitHub Releases"]
```

Function names are in Spanish: `guardar` = save, `listar` = list, `borrar` = delete, `alternar` = toggle, `cifrar` = encrypt.

## Release pipeline

```mermaid
flowchart LR
  A[Edit code] --> B[commit and push] --> C["tag v1.0.0-beta.N"]
  C --> D[GitHub Actions] --> E["compilar.py: .exe + installer + version.json"]
  E --> F[Releases] --> G[App detects it, checks SHA-256, installs]
```

## Performance method

Measure, find the cause, change only that, measure again, run regression tests.

| Cause | Fix |
|---|---|
| Every click re-rendered all 4 panels | Compare a `JSON.stringify` fingerprint; render only what changed |
| Background image reloaded on every restore | Load it only when missing |
| Off-screen items were drawn | `content-visibility: auto` |
| Reorder animation measured every item | Skip it above 40 items |
| Crypto library loaded at startup | Load it on first use |

With 150 items per panel (Chromium on Linux, beta.1 vs beta.2): toggle task 248 → 88 ms, +1% 224 → 75 ms, restore 180 → 64 ms.
