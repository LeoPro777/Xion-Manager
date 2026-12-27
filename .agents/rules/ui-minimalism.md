# Regla de Diseño Frontend: Cero Palabras Técnicas y Minimalismo Extremo (TRIAK Manager)

Esta regla aplica de forma obligatoria a **todas** las pantallas, modales, botones, mensajes de error, placeholders, tooltips y etiquetas visibles para el usuario final en el frontend (`frontend-web` y `mobile_app`).

---

## 1. Cero Palabras Técnicas (Prohibición Estricta)
El usuario final es un comerciante, dueño de negocio o cajero, **no un programador**. Queda estrictamente prohibido mostrar jerga técnica o de ingeniería en la interfaz.

| Prohibido (Técnico) | Usar en su lugar (Simple y Directo) |
| :--- | :--- |
| `SKU` | `Código` |
| `Slug` | `Enlace` o `Dirección web` |
| `UUID` / `Hardware UUID` | `ID de equipo` o no mostrarlo |
| `Kardex` | `Movimientos` o `Historial` |
| `Device Token` / `Token` | `Acceso vinculado` / `Sesión` |
| `OAuth` / `JWT` / `FedCM` | `Google` / `Inicio de sesión` |
| `RBAC` | `Permisos` |
| `WebP` / `Supabase Storage` | `Foto` / `Imagen` |
| `Payload` / `Endpoint` / `API` / `JSON` | *(Eliminar del texto visible)* |
| `Split-Tender` / `Bimonetario` | `Varios métodos de pago` / `USD y Bs` |
| `CxP` / `CxC` / `Ledger` | `Por pagar` / `Por cobrar` / `Estado de cuenta` |
| `Sync` / `Push` / `Pull` / `Offline-First` | `Actualizado` / `Conectado` / `Sin internet` |
| `Soft-delete` / `Cache` / `Bypass` | `Eliminado` / `Acceso rápido` |
| `Geolocalización` / `Coordenadas GPS` | `Mi ubicación` / `Ubicación` |
| `Multi-tenant` / `Masterbrand` | `Negocio` |

---

## 2. Mientras Menos Palabras, Mejor
* **Títulos:** 1 a 3 palabras máximo (ej. `Inventario`, `Sucursales`, `Catálogo`).
* **Subtítulos:** Eliminar párrafos explicativos largos. Si el control se entiende solo, **no añadir descripción**.
* **Botones:** Verbo corto y directo (`Guardar`, `Agregar`, `Copiar`, `Mi ubicación`, `Abrir`).
* **Mensajes de error:** Claros, humanos y accionables (ej. `"No se pudo guardar. Intenta de nuevo."` en vez de `"Error 422 Pydantic validation"`).
* **Espacio en blanco:** Priorizar jerarquía limpia, tarjetas sobrias y menos densidad visual.

---

## 3. Estándar del Módulo de Mapa Reutilizable
El componente de mapa (`LocationMapPicker` / `LocationPickerModal`) usado en toda la aplicación debe seguir exactamente estas dos modalidades (sin barra de búsqueda de direcciones):
1. **Mi ubicación:** Botón directo para posicionar el mapa en la ubicación actual del dispositivo.
2. **Enlace de Google Maps:** Campo inferior para pegar cualquier enlace de Google Maps (ej. `https://www.google.com/maps/@10.6325823,-71.7956323,...`) y mover el pin automáticamente a ese punto.
3. **Ubicación por defecto:** Al registrar un negocio o nueva sede sin ubicación previa, el mapa se posiciona automáticamente en la ubicación actual del dispositivo.
