# Configurar Google (una sola vez, solo el desarrollador)

1. Entra a <https://console.cloud.google.com> y crea un proyecto llamado `Mi Organizador`. No agregues cuenta de facturación.
2. **APIs y servicios → Biblioteca → Google Drive API → Habilitar.**
3. **Google Auth Platform → Información de la marca:** nombre de la app y tu correo. Público: **Externo**.
4. **Acceso a los datos → Agregar permisos:** `.../auth/drive.appdata`, `openid` y `.../auth/userinfo.email`.
5. **Público → Publicar la app** (si queda en "Prueba", la sesión caduca cada 7 días).
6. **Clientes → Crear cliente → Aplicación de escritorio.** Descarga el archivo JSON en ese momento.
7. En GitHub, tu repositorio → **Settings → Secrets and variables → Actions → New repository secret**.
   Nombre: `GOOGLE_CLIENT_JSON`. Valor: todo el contenido del archivo JSON.

No subas ese archivo al repositorio ni lo compartas. Para probar en tu PC, guárdalo como
`google_cliente.json` junto a `mi_organizador.py`.

**English:** create a Google Cloud project, enable the Drive API, set the audience to External, add the
`drive.appdata`, `openid` and email scopes, publish the app, create a *Desktop app* client, and store its
JSON in the repository secret `GOOGLE_CLIENT_JSON`.
