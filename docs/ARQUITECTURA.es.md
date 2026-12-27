# Cómo funciona Mi Organizador

[English version](ARCHITECTURE.en.md)

## Mapa del programa

```mermaid
flowchart LR
  U((Tú)) -->|clic| JS
  subgraph app["mi_organizador.py"]
    JS["Interfaz: HTML + CSS + JavaScript"] -->|window.pywebview.api| API["Python: clase Api"]
    API --> DB[("SQLite: datos.db")]
    API -->|datos| JS
  end
  API --> W["Windows: bandeja, ventana única, color de ventana"]
  API --> C["Respaldo cifrado .moorg"]
  API -->|HTTPS| GH["GitHub Releases"]
```

## Qué pasa al marcar una tarea

```mermaid
sequenceDiagram
  participant J as JavaScript
  participant P as Python
  participant D as SQLite
  J->>P: alternar("todos", id)
  P->>D: UPDATE
  J->>P: listar()
  P->>D: SELECT
  P-->>J: datos
  J->>J: redibuja solo el panel que cambió
```

## Dónde buscar cada cosa

| Quiero cambiar... | Busca en mi_organizador.py |
|---|---|
| Qué se guarda | `CREATE TABLE`, `def guardar` |
| Cuándo toca una rutina | `def _activa`, `def _racha_viva` |
| Orden y sorpresas | `function lista`, `function sorpresa` |
| Tablero en pantalla pequeña | `function estado`, `function tablero` |
| Menú | `function cuerpo`, `function persUI` |
| Traducciones | `const EN` |
| Cifrado | `def cifrar`, `def derivar` |

## Código base y actualizaciones

El programa es **el código del repositorio**. No es un parche encima de otro.

```mermaid
flowchart LR
  A[Editas el código] --> B[commit y push] --> C["etiqueta v1.0.0-beta.N"]
  C --> D[GitHub Actions] --> E["compilar.py: .exe + instalador + version.json"]
  E --> F[Releases] --> G[El programa lo detecta, verifica SHA-256 e instala]
```

Los archivos `subir_beta*.py` y `publicar.py` **no son parte del programa**: solo llevaban los cambios a tu repositorio. Puedes editar el código directamente y usar los comandos del README.

## Cómo se mejoró el rendimiento

No fue fuerza bruta. El método fue:

```mermaid
flowchart LR
  M1[1. Medir] --> C[2. Buscar la causa] --> A[3. Cambiar solo eso] --> M2[4. Medir otra vez] --> P[5. Probar que todo siga igual]
```

| Causa encontrada | Solución |
|---|---|
| Cada clic redibujaba los 4 paneles | Comparar una "huella" (`JSON.stringify`) y redibujar solo lo que cambió |
| Al restaurar se volvía a pedir la imagen de fondo | Pedirla solo si no está cargada |
| Las listas largas dibujaban lo que no se ve | `content-visibility: auto` |
| La animación medía cada elemento | Omitirla con más de 40 elementos |
| El cifrado se cargaba al abrir | Cargarlo cuando se usa |

Con 150 elementos por panel (medido en Chromium sobre Linux, beta.1 contra beta.2): marcar una tarea pasó de 248 a 88 ms, sumar 1% de 224 a 75 ms y restaurar de 180 a 64 ms.

## Cómo se buscaron errores

Un script con Playwright usa la interfaz en Chromium (agrega, edita, pulsa Esc, cambia el tamaño) conectado a la clase `Api` real. Lo propio de Windows (bandeja, ventana única, instalador) se prueba a mano.
