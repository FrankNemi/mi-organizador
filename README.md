# Mi Organizador — sitio oficial

Sitio estático para publicar con GitHub Pages. Incluye página principal, política de privacidad, condiciones de servicio y contacto.

## 1. Antes de publicar

Busca y reemplaza en los archivos:

- `[NOMBRE DEL DESARROLLADOR O RAZÓN SOCIAL]`
- `[CORREO DE CONTACTO]` y `[CORREO_DE_CONTACTO]`
- `[FECHA DE PUBLICACIÓN]`
- Todos los demás textos entre corchetes, especialmente en `privacidad.html` y `terminos.html`.

**No publiques los documentos legales sin completarlos.** La política de privacidad debe describir con exactitud los datos, permisos, SDK, servicios externos, autenticación y almacenamiento reales de la app. El contenido de esta plantilla no es asesoría legal.

## 2. Subir al repositorio

Copia los archivos de esta carpeta a la raíz del repositorio GitHub que usarás para el sitio y realiza commit/push.

## 3. Activar GitHub Pages

1. Abre el repositorio en GitHub.
2. Entra a **Settings → Pages**.
3. En **Build and deployment**, elige **Deploy from a branch**.
4. Selecciona la rama `main` (o la rama que uses) y la carpeta `/ (root)`.
5. Guarda y espera a que GitHub publique el sitio.

Si el repositorio es `USUARIO.github.io`, normalmente la dirección será `https://USUARIO.github.io/`.
Si es un repositorio de proyecto, normalmente será `https://USUARIO.github.io/NOMBRE-REPOSITORIO/`.

## 4. Enlaces para Google Auth Platform

Cuando GitHub Pages confirme que el sitio está publicado, usa:

- Página principal: `https://USUARIO.github.io/NOMBRE-REPOSITORIO/`
- Política de privacidad: `https://USUARIO.github.io/NOMBRE-REPOSITORIO/privacidad.html`
- Condiciones de servicio: `https://USUARIO.github.io/NOMBRE-REPOSITORIO/terminos.html`

Reemplaza `USUARIO` y `NOMBRE-REPOSITORIO` por los valores reales. Si el repositorio es `USUARIO.github.io`, elimina `NOMBRE-REPOSITORIO`.

En **Authorized domains** de Google Auth Platform, agrega el dominio anfitrión correspondiente, por ejemplo `github.io` si Google permite y acepta ese dominio para tu configuración. Si usas dominio propio, agrega ese dominio y configura DNS/propiedad según las indicaciones de Google.

## 5. Comprobación final

Abre cada URL en una ventana privada y verifica que:
- Carga sin iniciar sesión en GitHub.
- No hay enlaces rotos.
- La política y las condiciones están completas y corresponden a la app publicada.
- El correo de contacto funciona.
- Google puede acceder a las páginas públicamente.

GitHub Pages publica archivos estáticos; no procesa formularios ni almacena datos de usuarios.
