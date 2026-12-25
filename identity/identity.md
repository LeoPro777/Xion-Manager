# Guía de Identidad de Marca — TRIAK (Industries & Manager)

Este documento define los lineamientos visuales, verbales y técnicos de la marca **TRIAK** y su división de gestión empresarial **TRIAK Manager**, garantizando consistencia en interfaces web, aplicaciones móviles, escritorio y material corporativo.

---

## 1. Arquitectura de Marca

* **Marca Paraguas (Masterbrand):** `TRIAK` / `TRIAK Industries`
* **Ecosistema de Productos:**
  * **TRIAK Manager:** Portal central en la nube para gestión multisede, inventario, transferencias y sincronización.
  * **TRIAK POS:** Sistema de punto de venta offline-first (escritorio y móvil).
  * **TRIAK Pay:** Gestión de suscripciones SaaS y conciliación de pagos multimoneda.
  * **TRIAK Shop:** Plataforma de e-commerce y catálogos exportables.
  * **TRIAK Politic:** Plataforma de gestión organizacional y analítica.

---

## 2. El Isotipo (Símbolo Geométrico)

El isotipo de **TRIAK** es una estructura arquitectónica minimalista compuesta por:
* **4 ángulos superiores ascendentes:** Representan crecimiento, escalabilidad, arquitectura de software/sistemas y un núcleo de cuatro hermanos.
* **2 bloques base horizontales:** Representan solidez estructural, soporte continuo y el respaldo de dos pilares (padres).

### Reglas de Uso del Isotipo
* Mantener siempre la proporción original (`aspect-ratio: 1:1` o según el `viewBox` del SVG).
* No distorsionar, rotar, aplicar sombras difuminadas ni alterar el grosor de las líneas.
* **Área de resguardo:** Dejar un espacio libre alrededor del logotipo equivalente al menos a la altura de la letra **`A`** de `MANAGER`.

---

## 3. Paleta de Colores

La identidad visual se basa en un contraste alto, moderno y funcional, optimizado para interfaces minimalistas en modo claro (*Light Mode*) y oscuro (*Dark Mode*).

### Colores Principales

| Nombre | HEX | Uso Principal |
| :--- | :--- | :--- |
| **Triak Manager Orange** | `#FF7315` *(aprox. / validar con SVG)* | Isotipo y descriptor de submarca (`MANAGER`). Acentos, CTA primarios y estados activos en el portal Manager. |
| **Pure Black** | `#000000` | Wordmark `TRIAK` sobre fondos claros (`TMWHITE.svg`). |
| **Pure White** | `#FFFFFF` | Wordmark `TRIAK` sobre fondos oscuros (`TMBLACK.svg`). |

### Colores de Soporte (Recomendación para UI)
* **Fondo Oscuro Principal:** `#0D0D0D` / `#121212` (Ideal para el archivo `TMBLACK.svg`).
* **Fondo Claro Principal:** `#FFFFFF` / `#F8F9FA` (Ideal para el archivo `TMWHITE.svg`).
* **Acento Secundario (Ecosistema POS):** `#00A3FF` *(Cian)* — reservado exclusivamente para distinguir el ecosistema `TRIAK POS`.

---

## 4. Tipografía y Jerarquía del Logotipo

El logotipo combina dos niveles tipográficos con alto contraste de peso y espaciado:

1. **Wordmark (`TRIAK`):**
   * **Estilo:** Sans-serif geométrica de trazo grueso (*ExtraBold / Black*).
   * **Caja:** Mayúsculas sostenidas.
   * **Tracking:** Ajustado/cerrado para proyectar solidez y estabilidad.
2. **Descriptor (`MANAGER`):**
   * **Estilo:** Sans-serif geométrica de peso medio (*Medium / SemiBold*).
   * **Caja:** Mayúsculas sostenidas.
   * **Tracking:** Amplio (*letter-spacing* expandido) para equilibrar visualmente el ancho exacto de la palabra superior `TRIAK`.

---

## 5. Activos Oficiales (Assets)

| Archivo | Variante | Descripción | Contexto de Uso |
| :--- | :--- | :--- | :--- |
| `TMBLACK.svg` | Dark Mode | Isotipo y `MANAGER` en naranja; `TRIAK` en blanco. | Fondos negros, grises muy oscuros, *headers* oscuros o tarjetas *dark mode*. |
| `TMWHITE.svg` | Light Mode | Isotipo y `MANAGER` en naranja; `TRIAK` en negro. | Fondos blancos, grises claros, documentos impresos, facturas y *light mode*. |

> **Nota técnica:** Dado que `TMBLACK.svg` utiliza tipografía blanca, no debe colocarse sobre fondos blancos o transparentes sin un contenedor oscuro, ya que la palabra `TRIAK` perderá visibilidad.

---

## 6. Implementación Rápida en CSS / Tailwind

Variables base recomendadas para mantener la coherencia en proyectos frontend (React / Vite / Next.js):

```css
:root {
  --triak-orange: #FF7315;
  --triak-pos-cyan: #00A3FF;
  --triak-black: #000000;
  --triak-white: #FFFFFF;
}
