# 📜 Instrucciones de uso

[⬅️ Volver al README](README.md)

## ▶️ Cómo ejecutar

Necesitas Python instalado. Desde la carpeta principal del proyecto:

```bash
# Opcional: imágenes y sonido
python -m pip install pillow pygame-ce

cd Programa
python interfaz.py
```

## 🕹️ Controles

| Tecla | Acción |
|:---:|:---|
| `Flechas` / `WASD` | Moverse |
| `Z` / `Enter` | Interactuar |
| `C` / `I` | Abrir o cerrar la mochila |
| `ESC` | Cerrar la mochila, el baúl o la mesa debug |

## 🗺️ La sala

Acércate a un objeto y presiona `Z`.

| Lugar | Ubicación | Qué hace |
|:---|:---|:---|
| ⭐ Punto de guardado | Abajo a la izquierda | Guarda la partida |
| 📦 Baúl | Abajo a la derecha | Guarda y retira ítems |
| 🛠️ Puerta debug | Arriba al centro | Administra las recetas |

## 🎒 Mochila

Selecciona un ítem y elige:

- **USE / EQUIP:** lo consume o lo equipa.
- **INFO:** muestra su descripción.
- **DROP:** lo tira.

## 📦 Baúl dimensional

Selecciona un ítem y usa **Guardar ->** o **<- Retirar**. La mochila admite 12 ítems y el baúl 24.

## 🛠️ Puerta debug

1. Elige el tipo: Curación, Veneno, Arma o Armadura.
2. Escribe el nombre y un valor entero.
3. Presiona **Guardar Receta en Catálogo**.
4. Selecciona la receta y envíala a Kris o al baúl.

También puedes eliminarla con **Borrar receta**.

## 💔 Game Over

Si un veneno te deja sin vida, presiona **CONTINUE** o `Z` para volver al punto de guardado, o **GIVE UP** para salir.
