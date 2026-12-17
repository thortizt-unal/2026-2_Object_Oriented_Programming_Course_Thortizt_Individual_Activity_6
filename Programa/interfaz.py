from __future__ import annotations
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Optional

from dominio import (
    Arma,
    Armadura,
    BaulLlenoError,
    Curacion,
    Habitacion,
    IndiceInvalidoError,
    InventarioLlenoError,
    Item,
    ItemDuplicadoError,
    PersistenciaError,
    Veneno,
)
from persistencia import RepositorioArchivoJSON

# Soporte opcional para Pillow y Pygame (no rompe si no están instalados o faltan assets)
try:
    from PIL import Image, ImageTk  # type: ignore
    PIL_DISPONIBLE = True
except ImportError:
    PIL_DISPONIBLE = False

try:
    import pygame.mixer as mixer  # type: ignore
    mixer.init()
    AUDIO_DISPONIBLE = True
except Exception:
    AUDIO_DISPONIBLE = False


# PALETA Y CONSTANTES VISUALES ESTILO DELTARUNE

BG_NEGRO = "#000000"
BG_PANEL = "#090914"
BORDE_BLANCO = "#FFFFFF"
BORDE_AMARILLO = "#FFFF00"
TEXTO_BLANCO = "#FFFFFF"
TEXTO_AMARILLO = "#FFFF00"
TEXTO_GRIS = "#888899"
HP_VERDE = "#00FF00"
HP_ROJO = "#FF2A2A"
SOUL_ROJO = "#FF0000"
FUENTE_TITULO = ("Consolas", 13, "bold")
FUENTE_TEXTO = ("Consolas", 11)
FUENTE_PEQUENA = ("Consolas", 9)

ANCHO_CANVAS = 960
ALTO_CANVAS = 430
VELOCIDAD_KRIS = 8
TAMANO_KRIS = (38, 74)   # el doble del original (19x37), pixel art nítido
DIRECCIONES = ("abajo", "izquierda", "derecha", "arriba")
SECUENCIA_ESTRELLA = (0, 1, 2, 3, 4, 5)   # orden de los cuadros estrella_N.png
SECUENCIA_FUEGO = (0, 1, 2, 1)            # amarillo, naranja, rojo, naranja
MS_ANIMACION = 150                         # milisegundos por cuadro



# VENTANA MODAL: BAÚL DIMENSIONAL (KRIS <-> BAÚL)

class VentanaBaul(tk.Toplevel):
    def __init__(self, master: JuegoDeltaruneApp, habitacion: Habitacion) -> None:
        super().__init__(master)
        self.app = master
        self.habitacion = habitacion
        self.kris = habitacion.kris
        self.baul = habitacion.baul

        self.title("DIMENSIONAL BOX — Baúl de Almacenamiento")
        self.configure(bg=BG_NEGRO, padx=14, pady=14)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self._construir_ui()
        self._refrescar_listas()
        self.bind("<Escape>", lambda _: self.destroy())

    def _construir_ui(self) -> None:
        tk.Label(
            self,
            text="* DIMENSIONAL BOX (Transfiere ítems entre Kris y el Baúl)",
            bg=BG_NEGRO,
            fg=TEXTO_AMARILLO,
            font=FUENTE_TITULO,
        ).pack(anchor="w", pady=(0, 10))

        contenedor = tk.Frame(self, bg=BG_NEGRO)
        contenedor.pack(fill="both", expand=True)

        # Columna Izquierda: Inventario de Kris
        frame_kris = tk.LabelFrame(
            contenedor,
            text=" INVENTARIO DE KRIS (Máx. 12) ",
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            bd=2,
            relief="solid",
            padx=8,
            pady=8,
        )
        frame_kris.grid(row=0, column=0, padx=(0, 8), sticky="nsew")

        self.lbl_count_kris = tk.Label(
            frame_kris, text="0/12", bg=BG_PANEL, fg=TEXTO_AMARILLO, font=FUENTE_PEQUENA
        )
        self.lbl_count_kris.pack(anchor="e")

        self.list_kris = tk.Listbox(
            frame_kris,
            width=30,
            height=13,
            bg=BG_NEGRO,
            fg=TEXTO_BLANCO,
            selectbackground="#282855",
            selectforeground=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            exportselection=False,
        )
        self.list_kris.pack(pady=4)

        # Columna Central: Botones de transferencia
        frame_botones = tk.Frame(contenedor, bg=BG_NEGRO)
        frame_botones.grid(row=0, column=1, padx=6)

        tk.Button(
            frame_botones,
            text="Guardar ->",
            command=self._guardar_en_baul,
            bg=BG_PANEL,
            fg=TEXTO_AMARILLO,
            activebackground="#222244",
            activeforeground=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            width=12,
            bd=2,
            relief="ridge",
        ).pack(pady=8)

        tk.Button(
            frame_botones,
            text="<- Retirar",
            command=self._retirar_a_kris,
            bg=BG_PANEL,
            fg=TEXTO_AMARILLO,
            activebackground="#222244",
            activeforeground=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            width=12,
            bd=2,
            relief="ridge",
        ).pack(pady=8)

        # Columna Derecha: Baúl
        frame_baul = tk.LabelFrame(
            contenedor,
            text=" BAÚL DIMENSIONAL (Máx. 24) ",
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            bd=2,
            relief="solid",
            padx=8,
            pady=8,
        )
        frame_baul.grid(row=0, column=2, padx=(8, 0), sticky="nsew")

        self.lbl_count_baul = tk.Label(
            frame_baul, text="0/24", bg=BG_PANEL, fg=TEXTO_AMARILLO, font=FUENTE_PEQUENA
        )
        self.lbl_count_baul.pack(anchor="e")

        self.list_baul = tk.Listbox(
            frame_baul,
            width=30,
            height=13,
            bg=BG_NEGRO,
            fg=TEXTO_BLANCO,
            selectbackground="#282855",
            selectforeground=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            exportselection=False,
        )
        self.list_baul.pack(pady=4)

        # Barra inferior
        pie = tk.Frame(self, bg=BG_NEGRO)
        pie.pack(fill="x", pady=(10, 0))

        self.lbl_estado = tk.Label(
            pie,
            text="* Selecciona un ítem y presiona Guardar o Retirar.",
            bg=BG_NEGRO,
            fg=TEXTO_BLANCO,
            font=FUENTE_PEQUENA,
        )
        self.lbl_estado.pack(side="left")

        tk.Button(
            pie,
            text="Cerrar [ESC]",
            command=self.destroy,
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            font=FUENTE_PEQUENA,
            bd=2,
        ).pack(side="right")

    def _refrescar_listas(self) -> None:
        self.list_kris.delete(0, tk.END)
        for idx, item in enumerate(self.kris.inventario):
            self.list_kris.insert(tk.END, f"{idx + 1:02d}. {item.nombre}")
        self.lbl_count_kris.config(
            text=f"{len(self.kris.inventario)}/{self.kris.CAPACIDAD_INVENTARIO}"
        )

        self.list_baul.delete(0, tk.END)
        for idx, item in enumerate(self.baul.items_guardados):
            self.list_baul.insert(tk.END, f"{idx + 1:02d}. {item.nombre}")
        self.lbl_count_baul.config(
            text=f"{len(self.baul.items_guardados)}/{self.baul.capacidad_max}"
        )
        self.app.actualizar_hud()

    def _guardar_en_baul(self) -> None:
        sel = self.list_kris.curselection()
        if not sel:
            self.lbl_estado.config(text="* Selecciona primero un ítem de Kris.", fg=TEXTO_AMARILLO)
            return
        try:
            item = self.baul.guardar_desde_kris(self.kris, sel[0])
            self.app.reproducir_sonido("item")
            self._refrescar_listas()
            self.lbl_estado.config(
                text=f"* Guardaste '{item.nombre}' en el baúl.", fg=HP_VERDE
            )
            self.app.mostrar_dialogo(f"* Guardaste {item.nombre} en el Baúl Dimensional.")
        except (BaulLlenoError, IndiceInvalidoError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)

    def _retirar_a_kris(self) -> None:
        sel = self.list_baul.curselection()
        if not sel:
            self.lbl_estado.config(text="* Selecciona primero un ítem del baúl.", fg=TEXTO_AMARILLO)
            return
        try:
            item = self.baul.retirar_hacia_kris(self.kris, sel[0])
            self.app.reproducir_sonido("item")
            self._refrescar_listas()
            self.lbl_estado.config(
                text=f"* Retiraste '{item.nombre}' al bolsillo.", fg=HP_VERDE
            )
            self.app.mostrar_dialogo(f"* Retiraste {item.nombre} del Baúl Dimensional.")
        except (InventarioLlenoError, IndiceInvalidoError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)


# VENTANA MODAL: MESA DE DEBUG (CATÁLOGO DE RECETAS E INSTANCIACIÓN)

class VentanaDebug(tk.Toplevel):
    def __init__(self, master: JuegoDeltaruneApp, habitacion: Habitacion) -> None:
        super().__init__(master)
        self.app = master
        self.habitacion = habitacion
        self.catalogo = habitacion.catalogo

        self.title("DEBUG TABLE — Generador y Catálogo de Ítems")
        self.configure(bg=BG_NEGRO, padx=14, pady=14)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()

        self._construir_ui()
        self._refrescar_catalogo()
        self.bind("<Escape>", lambda _: self.destroy())

    def _construir_ui(self) -> None:
        tk.Label(
            self,
            text="* MESA DE DEBUG (Las recetas creadas se guardan al instante en catalogo_debug.txt)",
            bg=BG_NEGRO,
            fg=TEXTO_AMARILLO,
            font=FUENTE_TITULO,
        ).pack(anchor="w", pady=(0, 10))

        contenedor = tk.Frame(self, bg=BG_NEGRO)
        contenedor.pack(fill="both", expand=True)

        # Panel Izquierdo: Recetas registradas
        panel_izq = tk.LabelFrame(
            contenedor,
            text=" RECETAS REGISTRADAS ",
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            bd=2,
            relief="solid",
            padx=8,
            pady=8,
        )
        panel_izq.grid(row=0, column=0, padx=(0, 10), sticky="nsew")

        self.list_recetas = tk.Listbox(
            panel_izq,
            width=36,
            height=13,
            bg=BG_NEGRO,
            fg=TEXTO_BLANCO,
            selectbackground="#282855",
            selectforeground=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            exportselection=False,
        )
        self.list_recetas.pack(pady=(0, 8))
        self.list_recetas.bind("<<ListboxSelect>>", self._cargar_receta)

        btn_frame = tk.Frame(panel_izq, bg=BG_PANEL)
        btn_frame.pack(fill="x")

        tk.Button(
            btn_frame,
            text="+ Dar a Kris",
            command=self._instanciar_kris,
            bg="#152515",
            fg=HP_VERDE,
            font=FUENTE_PEQUENA,
            width=15,
        ).pack(side="left", padx=(0, 4))

        tk.Button(
            btn_frame,
            text="+ Enviar al Baúl",
            command=self._instanciar_baul,
            bg="#151530",
            fg=TEXTO_AMARILLO,
            font=FUENTE_PEQUENA,
            width=16,
        ).pack(side="right")

        tk.Button(
            panel_izq,
            text="Borrar receta",
            command=self._borrar_receta,
            bg="#251515",
            fg=HP_ROJO,
            font=FUENTE_PEQUENA,
        ).pack(fill="x", pady=(6, 0))

        # Panel Derecho: Crear nueva plantilla de ítem
        panel_der = tk.LabelFrame(
            contenedor,
            text=" REGISTRAR NUEVA RECETA ",
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            font=FUENTE_TEXTO,
            bd=2,
            relief="solid",
            padx=10,
            pady=8,
        )
        panel_der.grid(row=0, column=1, sticky="nsew")

        tk.Label(panel_der, text="Tipo de Ítem:", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA).grid(
            row=0, column=0, sticky="w", pady=3
        )
        self.combo_tipo = ttk.Combobox(
            panel_der,
            values=["Curacion", "Veneno", "Arma", "Armadura"],
            state="readonly",
            width=24,
        )
        self.combo_tipo.current(0)
        self.combo_tipo.grid(row=0, column=1, pady=3)
        self.combo_tipo.bind("<<ComboboxSelected>>", self._actualizar_etiqueta_stat)

        tk.Label(panel_der, text="Nombre:", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA).grid(
            row=1, column=0, sticky="w", pady=3
        )
        self.entry_nombre = tk.Entry(panel_der, bg=BG_NEGRO, fg=TEXTO_BLANCO, insertbackground=TEXTO_BLANCO, width=27)
        self.entry_nombre.grid(row=1, column=1, pady=3)

        tk.Label(panel_der, text="Descripción:", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA).grid(
            row=2, column=0, sticky="w", pady=3
        )
        self.entry_desc = tk.Entry(panel_der, bg=BG_NEGRO, fg=TEXTO_BLANCO, insertbackground=TEXTO_BLANCO, width=27)
        self.entry_desc.grid(row=2, column=1, pady=3)

        self.lbl_stat = tk.Label(
            panel_der, text="Puntos Curación:", bg=BG_PANEL, fg=TEXTO_AMARILLO, font=FUENTE_PEQUENA
        )
        self.lbl_stat.grid(row=3, column=0, sticky="w", pady=3)
        self.entry_stat = tk.Entry(panel_der, bg=BG_NEGRO, fg=TEXTO_BLANCO, insertbackground=TEXTO_BLANCO, width=27)
        self.entry_stat.insert(0, "10")
        self.entry_stat.grid(row=3, column=1, pady=3)

        tk.Label(panel_der, text="Sprite (.png):", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA).grid(
            row=4, column=0, sticky="w", pady=3
        )
        self.entry_sprite = tk.Entry(panel_der, bg=BG_NEGRO, fg=TEXTO_BLANCO, insertbackground=TEXTO_BLANCO, width=27)
        self.entry_sprite.insert(0, "custom_item.png")
        self.entry_sprite.grid(row=4, column=1, pady=3)

        tk.Label(
            panel_der, text="Msg Muerte (Veneno):", bg=BG_PANEL, fg=TEXTO_GRIS, font=FUENTE_PEQUENA
        ).grid(row=5, column=0, sticky="w", pady=3)
        self.entry_muerte = tk.Entry(panel_der, bg=BG_NEGRO, fg=TEXTO_BLANCO, insertbackground=TEXTO_BLANCO, width=27)
        self.entry_muerte.insert(0, "El veneno consumió tu determinación...")
        self.entry_muerte.grid(row=5, column=1, pady=3)

        tk.Button(
            panel_der,
            text="Guardar Receta en Catálogo",
            command=self._crear_receta,
            bg="#222244",
            fg=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            bd=2,
            relief="ridge",
        ).grid(row=6, column=0, columnspan=2, pady=(12, 4), sticky="ew")

        tk.Button(
            panel_der,
            text="Actualizar receta (Update)",
            command=self._actualizar_receta,
            bg="#222244",
            fg=HP_VERDE,
            font=FUENTE_TEXTO,
            bd=2,
            relief="ridge",
        ).grid(row=7, column=0, columnspan=2, pady=4, sticky="ew")

        # Pie
        pie = tk.Frame(self, bg=BG_NEGRO)
        pie.pack(fill="x", pady=(10, 0))

        self.lbl_estado = tk.Label(
            pie, text="* Listo para fabricar ítems.", bg=BG_NEGRO, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA
        )
        self.lbl_estado.pack(side="left")

        tk.Button(
            pie, text="Cerrar [ESC]", command=self.destroy, bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA
        ).pack(side="right")

    def _actualizar_etiqueta_stat(self, _event: object = None) -> None:
        tipo = self.combo_tipo.get()
        etiquetas = {
            "Curacion": "Puntos Curación:",
            "Veneno": "Puntos Daño:",
            "Arma": "Bono Ataque (AT):",
            "Armadura": "Bono Defensa (DF):",
        }
        self.lbl_stat.config(text=etiquetas.get(tipo, "Valor:"))

    def _refrescar_catalogo(self) -> None:
        self._recetas_actuales: list[Item] = self.catalogo.listar_recetas()
        self.list_recetas.delete(0, tk.END)
        for item in self._recetas_actuales:
            etiqueta = type(item).__name__
            if isinstance(item, Curacion):
                detalle = f"+{item.pts_curacion} HP"
            elif isinstance(item, Veneno):
                detalle = f"-{item.pts_dano} HP"
            elif isinstance(item, Arma):
                detalle = f"+{item.bono_stat} AT"
            elif isinstance(item, Armadura):
                detalle = f"+{item.bono_stat} DF"
            else:
                detalle = ""
            self.list_recetas.insert(tk.END, f"[{etiqueta}] {item.nombre} ({detalle})")
        
    def _cargar_receta(self, _event: object = None) -> None:
        sel = self.list_recetas.curselection()
        if not sel:
            return
        item = self._recetas_actuales[sel[0]]
        self.combo_tipo.set(type(item).__name__)
        self._actualizar_etiqueta_stat()
        if isinstance(item, Curacion):
            valor = item.pts_curacion
        elif isinstance(item, Veneno):
            valor = item.pts_dano
        else:
            valor = item.bono_stat
        campos = [
            (self.entry_nombre, item.nombre),
            (self.entry_desc, item.descripcion),
            (self.entry_stat, valor),
            (self.entry_sprite, item.id_sprite),
        ]
        if isinstance(item, Veneno):
            campos.append((self.entry_muerte, item.mensaje_muerte))
        for entrada, texto in campos:
            entrada.delete(0, tk.END)
            entrada.insert(0, str(texto))

    def _actualizar_receta(self) -> None:
        anterior = self._nombre_seleccionado()
        if not anterior:
            return
        tipo = self.combo_tipo.get()
        clases = {"Curacion": Curacion, "Veneno": Veneno, "Arma": Arma, "Armadura": Armadura}
        try:
            try:
                valor = int(self.entry_stat.get().strip())
            except ValueError:
                raise ValueError("El valor debe ser un número entero.") from None
            datos = [
                self.entry_nombre.get().strip(),
                self.entry_desc.get().strip() or "Ítem creado en la Mesa de Debug.",
                self.entry_sprite.get().strip() or "default.png",
                valor,
            ]
            if tipo == "Veneno":
                datos.append(self.entry_muerte.get().strip() or "Has caído...")
            plantilla = clases[tipo](*datos)
            self.catalogo.actualizar_receta(anterior, plantilla)
            self.app.reproducir_sonido("power")
            self._refrescar_catalogo()
            self.lbl_estado.config(text=f"* Receta '{plantilla.nombre}' actualizada.", fg=HP_VERDE)
        except (ValueError, KeyError, ItemDuplicadoError, PersistenciaError, OSError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)

    def _crear_receta(self) -> None:
        tipo = self.combo_tipo.get()
        nombre = self.entry_nombre.get().strip()
        desc = self.entry_desc.get().strip() or "Ítem creado en la Mesa de Debug."
        sprite = self.entry_sprite.get().strip() or "default.png"
        msg_muerte = self.entry_muerte.get().strip() or "Has caído..."

        try:
            # mensaje claro en español si el valor no es un entero
            try:
                valor = int(self.entry_stat.get().strip())
            except ValueError:
                raise ValueError("El valor debe ser un número entero.") from None

            plantilla: Item
            if tipo == "Curacion":
                plantilla = Curacion(nombre, desc, sprite, valor)
            elif tipo == "Veneno":
                plantilla = Veneno(nombre, desc, sprite, valor, msg_muerte)
            elif tipo == "Arma":
                    plantilla = Arma(nombre, desc, sprite, valor)
            else:
                plantilla = Armadura(nombre, desc, sprite, valor)

            self.catalogo.registrar_receta(plantilla, persistir=True)
            self.app.reproducir_sonido("power")
            self._refrescar_catalogo()
            self.entry_nombre.delete(0, tk.END)
            self.entry_desc.delete(0, tk.END)
            self.lbl_estado.config(
                text=f"* Receta '{plantilla.nombre}' guardada en catalogo_debug.txt.", fg=HP_VERDE
            )
            self.app.mostrar_dialogo(f"* Se registró '{plantilla.nombre}' en el Catálogo DEBUG.")
        # también captura errores al guardar el archivo
        except (ValueError, ItemDuplicadoError, PersistenciaError, OSError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)

    def _nombre_seleccionado(self) -> Optional[str]:
        sel = self.list_recetas.curselection()
        if not sel:
            self.lbl_estado.config(text="* Selecciona una receta de la lista izquierda.", fg=TEXTO_AMARILLO)
            return None
        return self._recetas_actuales[sel[0]].nombre

    def _borrar_receta(self) -> None:
        nombre = self._nombre_seleccionado()
        if not nombre:
            return
        if not messagebox.askyesno(
            "Borrar receta",
            f"¿Borrar la receta '{nombre}' del catálogo?\nTambién se elimina de catalogo_debug.txt.",
            parent=self,
        ):
            return
        try:
            self.catalogo.eliminar_receta(nombre, persistir=True)
            self.app.reproducir_sonido("drop")
            self._refrescar_catalogo()
            self.lbl_estado.config(text=f"* Receta '{nombre}' borrada del catálogo.", fg=HP_ROJO)
            self.app.mostrar_dialogo(f"* Se borró '{nombre}' del Catálogo DEBUG.", TEXTO_GRIS)
        except (KeyError, PersistenciaError, OSError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)

    def _instanciar_kris(self) -> None:
        nombre = self._nombre_seleccionado()
        if not nombre:
            return
        try:
            item = self.catalogo.instanciar_a_inventario(nombre, self.habitacion.kris)
            self.app.reproducir_sonido("item")
            self.app.actualizar_hud()
            self.lbl_estado.config(
                text=f"* '{item.nombre}' añadido al bolsillo de Kris.", fg=HP_VERDE
            )
            self.app.mostrar_dialogo(f"* Obtuviste {item.nombre} en tu inventario.")
        except (InventarioLlenoError, KeyError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)

    def _instanciar_baul(self) -> None:
        nombre = self._nombre_seleccionado()
        if not nombre:
            return
        try:
            item = self.catalogo.instanciar_a_baul(nombre, self.habitacion.baul)
            self.app.reproducir_sonido("item")
            self.lbl_estado.config(
                text=f"* '{item.nombre}' enviado al Baúl Dimensional.", fg=HP_VERDE
            )
            self.app.mostrar_dialogo(f"* Se envió {item.nombre} directo al Baúl.")
        except (BaulLlenoError, KeyError) as exc:
            self.lbl_estado.config(text=f"! {exc}", fg=HP_ROJO)


# VENTANA PRINCIPAL DEL JUEGO (HABITACIÓN, HUD, INVENTARIO Y GAME OVER)

class JuegoDeltaruneApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("DELTARUNE — Sistema de Inventario y Habitación (POO)")
        self.configure(bg=BG_NEGRO)
        self.resizable(False, False)
        self._direccion: str = "abajo"
        self._frame_obj: int = 0
        self._item_estrella: Optional[int] = None
        self._item_fuego: Optional[int] = None
        self._frame_anim: int = 0
        self._tick_anim: int = 0
        self._ultimo_dibujo: Optional[tuple] = None


        # Inicialización de Persistencia y Dominio
        self.repositorio = RepositorioArchivoJSON()
        self.habitacion = Habitacion(
            "Sala de Pruebas", spawn_x=480, spawn_y=280, repositorio=self.repositorio
        )
        self.repositorio.inicializar_habitacion(self.habitacion)
        self.kris = self.habitacion.kris

        # Estado de controles y UI
        self._teclas_activas: set[str] = set()
        self._menu_abierto: bool = False
        self._game_over_activo: bool = False
        self._imagenes_cache: dict[str, object] = {}
        self._sonidos: dict[str, object] = {}
        self._ruta_musica_fondo: Optional[Path] = None
        self._ruta_musica_derrota: Optional[Path] = None

        # Zonas interactivas de la habitación (x1, y1, x2, y2)
        self.zona_estrella = (50, 330, 100, 380)    # esquina inferior izquierda
        self.zona_baul = (860, 335, 910, 380)       # esquina inferior derecha
        self.zona_debug = (435, 42, 525, 164)       # puerta, al centro de la pared
        self.obstaculos = [self.zona_estrella, self.zona_baul, self.zona_debug]

        self._construir_interfaz()
        self._cargar_sprites_opcionales()
        self._cargar_audio()
        self._reproducir_musica_fondo()
        self._dibujar_escena()
        self.actualizar_hud()
        self.mostrar_dialogo(
            "* Bienvenido a la Sala de Pruebas. Muévete con [Flechas/WASD], interactúa con [Z/Enter] y abre tu mochila con [C]."
        )

        # Bindings de teclado
        self.bind("<KeyPress>", self._on_key_press)
        self.bind("<KeyRelease>", self._on_key_release)
        self.after(25, self._bucle_movimiento)
        self.after(MS_ANIMACION, self._animar_objetos)

    # CONSTRUCCIÓN DE LAYOUT

    def _construir_interfaz(self) -> None:
        # 1. Barra Superior (HUD estilo Deltarune)
        self.frame_hud = tk.Frame(
            self, bg=BG_PANEL, bd=2, relief="solid", highlightbackground=BORDE_BLANCO, padx=12, pady=8
        )
        self.frame_hud.pack(fill="x", padx=12, pady=(10, 6))

        self.lbl_nombre_kris = tk.Label(
            self.frame_hud, text="KRIS   LV 1", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_TITULO
        )
        self.lbl_nombre_kris.grid(row=0, column=0, sticky="w", padx=(0, 18))

        tk.Label(self.frame_hud, text="HP", bg=BG_PANEL, fg=TEXTO_AMARILLO, font=FUENTE_TITULO).grid(
            row=0, column=1, padx=(0, 6)
        )
        self.canvas_hp = tk.Canvas(
            self.frame_hud, width=110, height=16, bg=HP_ROJO, highlightthickness=1, highlightbackground=BORDE_BLANCO
        )
        self.canvas_hp.grid(row=0, column=2, padx=(0, 8))
        self.barra_hp_verde = self.canvas_hp.create_rectangle(0, 0, 110, 16, fill=HP_VERDE, width=0)

        self.lbl_hp_texto = tk.Label(
            self.frame_hud, text="20/20", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_TITULO
        )
        self.lbl_hp_texto.grid(row=0, column=3, padx=(0, 20))

        self.lbl_stats = tk.Label(
            self.frame_hud, text="AT: 10 (+0) | DF: 2 (+0)", bg=BG_PANEL, fg=TEXTO_AMARILLO, font=FUENTE_TEXTO
        )
        self.lbl_stats.grid(row=0, column=4, padx=(0, 20))

        self.lbl_equipo = tk.Label(
            self.frame_hud, text="Arma: Pencil | Armadura: Bandage", bg=BG_PANEL, fg=TEXTO_BLANCO, font=FUENTE_PEQUENA
        )
        self.lbl_equipo.grid(row=0, column=5, sticky="e")

        # 2. Área Central: Canvas de la Habitación
        self.canvas = tk.Canvas(
            self,
            width=ANCHO_CANVAS,
            height=ALTO_CANVAS,
            bg="#111122",
            highlightthickness=3,
            highlightbackground=BORDE_BLANCO,
        )
        self.canvas.pack(padx=12, pady=4)

        # Panel superpuesto de Inventario (oculto hasta presionar [C] o [I])
        self.panel_inventario = tk.Frame(
            self.canvas,
            bg=BG_NEGRO,
            bd=3,
            relief="solid",
            highlightbackground=BORDE_BLANCO,
            highlightthickness=2,
            padx=12,
            pady=10,
        )
        self._construir_panel_inventario()

        # 3. Caja de Diálogo Inferior estilo Deltarune
        self.frame_dialogo = tk.Frame(
            self,
            bg=BG_NEGRO,
            bd=3,
            relief="solid",
            highlightbackground=BORDE_BLANCO,
            highlightthickness=2,
            padx=14,
            pady=10,
            height=95,
        )
        self.frame_dialogo.pack(fill="x", padx=12, pady=(6, 10))
        self.frame_dialogo.pack_propagate(False)

        self.lbl_dialogo = tk.Label(
            self.frame_dialogo,
            text="* ...",
            bg=BG_NEGRO,
            fg=TEXTO_BLANCO,
            font=FUENTE_TITULO,
            justify="left",
            anchor="nw",
            wraplength=730,
        )
        self.lbl_dialogo.pack(fill="both", expand=True)

        self.lbl_ayuda = tk.Label(
            self.frame_dialogo,
            text="[Flechas/WASD] Mover   [Z/Enter] Interactuar   [C/I] Inventario   [ESC] Cerrar menú",
            bg=BG_NEGRO,
            fg=TEXTO_GRIS,
            font=FUENTE_PEQUENA,
            anchor="e",
        )
        self.lbl_ayuda.pack(side="bottom", anchor="e")

    def _construir_panel_inventario(self) -> None:
        cabecera = tk.Frame(self.panel_inventario, bg=BG_NEGRO)
        cabecera.pack(fill="x", pady=(0, 6))

        tk.Label(
            cabecera, text="ITEM — MOCHILA DE KRIS (12 SLOTS)", bg=BG_NEGRO, fg=TEXTO_AMARILLO, font=FUENTE_TITULO
        ).pack(side="left")

        tk.Button(
            cabecera,
            text="X",
            command=self._alternar_menu_inventario,
            bg=BG_PANEL,
            fg=HP_ROJO,
            font=FUENTE_PEQUENA,
            bd=1,
        ).pack(side="right")

        self.list_inv = tk.Listbox(
            self.panel_inventario,
            width=44,
            height=10,
            bg=BG_PANEL,
            fg=TEXTO_BLANCO,
            selectbackground="#2A2A5A",
            selectforeground=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            bd=1,
            relief="solid",
        )
        self.list_inv.pack(pady=4)

        fila_acciones = tk.Frame(self.panel_inventario, bg=BG_NEGRO)
        fila_acciones.pack(fill="x", pady=(6, 0))

        tk.Button(
            fila_acciones,
            text="USE / EQUIP",
            command=self._accion_usar_item,
            bg=BG_PANEL,
            fg=HP_VERDE,
            font=FUENTE_TEXTO,
            width=13,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            fila_acciones,
            text="INFO",
            command=self._accion_info_item,
            bg=BG_PANEL,
            fg=TEXTO_AMARILLO,
            font=FUENTE_TEXTO,
            width=11,
        ).pack(side="left", padx=6)

        tk.Button(
            fila_acciones,
            text="DROP",
            command=self._accion_tirar_item,
            bg=BG_PANEL,
            fg=HP_ROJO,
            font=FUENTE_TEXTO,
            width=11,
        ).pack(side="right")


    # CARGA OPCIONAL DE SPRITES Y AUDIO

    def _cargar_sprites_opcionales(self) -> None:
        if not PIL_DISPONIBLE:
            print("[sprites] Pillow NO está instalado en este Python. Ejecuta: python -m pip install pillow")
            return
        assets_dir = Path(__file__).resolve().parent / "assets"
        sprites_dir = assets_dir / "sprites"
        print(f"[sprites] Buscando en: {sprites_dir}  (existe: {sprites_dir.exists()})")

        archivos = {
            "fondo": ("fondo.png", (ANCHO_CANVAS, ALTO_CANVAS)),
            "kris": ("kris.png", TAMANO_KRIS),
            "estrella": ("estrella.png", (40, 38)),
            "baul": ("baul.png", (40, 38)),
            "mesa": ("mesa.png", (90, 122)),
            
        }
        for direccion in DIRECCIONES:
            for n in range(4):
                archivos[f"kris_{direccion}_{n}"] = (f"kris_{direccion}_{n}.png", TAMANO_KRIS)
        
        for n in range(6):
            archivos[f"estrella_{n}"] = (f"estrella_{n}.png", (40, 38))
        for n in range(3):
            archivos[f"fuego_{n}"] = (f"fuego_{n}.png", (78, 32))

        for clave, (nombre_archivo, tamano) in archivos.items():
            ruta = sprites_dir / nombre_archivo
            if not ruta.exists():
                ruta = assets_dir / nombre_archivo
            if ruta.exists():
                try:
                    img = Image.open(ruta).convert("RGBA").resize(tamano, Image.Resampling.NEAREST)
                    self._imagenes_cache[clave] = ImageTk.PhotoImage(img)
                except Exception as exc:
                    print(f"[sprites] Error cargando {ruta.name}: {exc}")
            else:
                print(f"[sprites] No encontrado: {nombre_archivo}")

    def _cargar_audio(self) -> None:
        if not AUDIO_DISPONIBLE:
            return
        carpeta_audio = Path(__file__).resolve().parent / "assets" / "musica"
        if not carpeta_audio.exists():
            return

        efectos = {
            "save": "snd-save.ogg",
            "power": "snd-power.ogg",
            "swallow": "snd-swallow.ogg",
            "item": "snd-item-ch1.ogg",
            "hurt": "snd-hurt1.ogg",
            "break": "snd-break1.ogg",
            "drop": "snd-item-ch1.ogg",
        }
        for clave, archivo in efectos.items():
            ruta = carpeta_audio / archivo
            if ruta.exists():
                try:
                    self._sonidos[clave] = mixer.Sound(str(ruta))
                except Exception:
                    pass
        ruta_fondo = carpeta_audio / "dump.wav"
        if ruta_fondo.exists():
            self._ruta_musica_fondo = ruta_fondo
                        
        ruta_defeat = carpeta_audio / "AUDIO_DEFEAT.ogg"
        if ruta_defeat.exists():
            self._ruta_musica_derrota = ruta_defeat
            
    def _reproducir_musica_fondo(self) -> None:
        if AUDIO_DISPONIBLE and self._ruta_musica_fondo is not None:
            try:
                mixer.music.load(str(self._ruta_musica_fondo))
                mixer.music.set_volume(0.35)
                mixer.music.play(-1)
            except Exception:
                pass
            
    def reproducir_sonido(self, clave: str) -> None:
        sonido = self._sonidos.get(clave)
        if sonido is not None:
            try:
                sonido.play()  # type: ignore[attr-defined]
            except Exception:
                pass


    # RENDERIZADO EN CANVAS

    def _dibujar_escena(self) -> None:
        self.canvas.delete("mundo")

        if "fondo" in self._imagenes_cache:
            self.canvas.create_image(0, 0, anchor="nw", image=self._imagenes_cache["fondo"], tags="mundo")  # type: ignore[arg-type]
        else:
            # Piso cuadriculado estilo Church
            for x in range(40, ANCHO_CANVAS - 40, 40):
                for y in range(40, ALTO_CANVAS - 40, 40):
                    color = "#181830" if ((x + y) // 40) % 2 == 0 else "#141428"
                    self.canvas.create_rectangle(x, y, x + 40, y + 40, fill=color, outline="", tags="mundo")
            # Paredes de la sala
            self.canvas.create_rectangle(
                36, 36, ANCHO_CANVAS - 36, ALTO_CANVAS - 36, outline="#4A4A8A", width=4, tags="mundo"
            )
            self.canvas.create_text(
                ANCHO_CANVAS // 2,
                58,
                text=f"~ {self.habitacion.nombre_sala.upper()} ~",
                fill="#6A6AAA",
                font=FUENTE_TEXTO,
                tags="mundo",
            )

        # 1. Estrella de Guardado (Checkpoint)
        x1, y1, x2, y2 = self.zona_estrella
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        self._item_estrella = None
        clave_est = "estrella_0" if "estrella_0" in self._imagenes_cache else "estrella"
        if clave_est in self._imagenes_cache:
            self._item_estrella = self.canvas.create_image(
                cx, cy, image=self._imagenes_cache[clave_est], tags="mundo"  # type: ignore[arg-type]
            )
        else:
            puntos = [
                cx, y1 + 4,
                cx + 7, cy - 6,
                x2 - 4, cy,
                cx + 7, cy + 6,
                cx, y2 - 4,
                cx - 7, cy + 6,
                x1 + 4, cy,
                cx - 7, cy - 6,
            ]
            self.canvas.create_polygon(puntos, fill="#FFFF00", outline="#FFAA00", width=2, tags="mundo")
        self.canvas.create_text(cx, y2 + 12, text="Punto de Guardado", fill=TEXTO_AMARILLO, font=FUENTE_PEQUENA, tags="mundo")

        # 2. Baúl Dimensional
        x1, y1, x2, y2 = self.zona_baul
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        if "baul" in self._imagenes_cache:
            self.canvas.create_image(cx, cy, image=self._imagenes_cache["baul"], tags="mundo")  # type: ignore[arg-type]
        else:
            self.canvas.create_rectangle(x1, y1, x2, y2, fill="#5C3A21", outline="#D4AF37", width=2, tags="mundo")
            self.canvas.create_line(x1, cy, x2, cy, fill="#D4AF37", width=2, tags="mundo")
            self.canvas.create_rectangle(cx - 5, cy - 4, cx + 5, cy + 6, fill="#FFD700", outline="", tags="mundo")
        self.canvas.create_text(cx, y2 + 12, text="BAÚL", fill=TEXTO_BLANCO, font=FUENTE_PEQUENA, tags="mundo")

        # 3. Mesa de Debug
        x1, y1, x2, y2 = self.zona_debug
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        self._item_fuego = None
        if "mesa" in self._imagenes_cache:
            self.canvas.create_image(cx, cy, image=self._imagenes_cache["mesa"], tags="mundo")  # type: ignore[arg-type]
            if "fuego_0" in self._imagenes_cache:
                self._item_fuego = self.canvas.create_image(
                    cx, y2 + 12, image=self._imagenes_cache["fuego_0"], tags="mundo"  # type: ignore[arg-type]
                )
        else:
            self.canvas.create_rectangle(x1, y1, x2, y2, fill="#1E3A5F", outline="#00E5FF", width=2, tags="mundo")
            self.canvas.create_text(cx, cy, text="DBG", fill="#00E5FF", font=FUENTE_TITULO, tags="mundo")
        self.canvas.create_text(cx, y2 + 12, text="PUERTA DEBUG", fill="#00E5FF", font=FUENTE_PEQUENA, tags="mundo")

        # 4. Sprite / Avatar de Kris
        self._dibujar_kris()

    def _dibujar_kris(self) -> None:
        self.canvas.delete("kris")
        kx, ky = self.kris.pos_x, self.kris.pos_y

        clave = f"kris_{self._direccion}_{self._frame_anim}"
        if clave not in self._imagenes_cache:
            clave = "kris"  # respaldo: sprite único

        if clave in self._imagenes_cache:
            self.canvas.create_image(kx, ky, image=self._imagenes_cache[clave], tags="kris")  # type: ignore[arg-type]
        else:
            # Avatar dibujado (si no hay sprites)
            self.canvas.create_rectangle(kx - 12, ky - 20, kx + 12, ky - 4, fill="#38BDF8", outline="#0284C7", tags="kris")
            self.canvas.create_rectangle(kx - 13, ky - 22, kx + 13, ky - 13, fill="#1E1B4B", outline="", tags="kris")
            self.canvas.create_rectangle(kx - 14, ky - 4, kx + 14, ky + 14, fill="#1E293B", outline="#94A3B8", tags="kris")
            self.canvas.create_polygon(
                kx - 14, ky - 2, kx - 20, ky + 14, kx - 8, ky + 14, fill="#EC4899", outline="", tags="kris"
            )
            self.canvas.create_rectangle(kx - 10, ky + 14, kx - 2, ky + 22, fill="#0F172A", tags="kris")
            self.canvas.create_rectangle(kx + 2, ky + 14, kx + 10, ky + 22, fill="#0F172A", tags="kris")


    # ACTUALIZACIÓN DE HUD, DIÁLOGOS Y MENÚ DE INVENTARIO

    def actualizar_hud(self) -> None:
        self.lbl_nombre_kris.config(text=f"KRIS   LV {self.kris.LV}")
        self.lbl_hp_texto.config(text=self.kris.vida_actual)

        ratio = max(0.0, min(1.0, self.kris.vida / self.kris.VIDA_MAX))
        self.canvas_hp.coords(self.barra_hp_verde, 0, 0, int(110 * ratio), 16)

        at_total = self.kris.AT_BASE + self.kris.bono_at
        df_total = self.kris.DF_BASE + self.kris.bono_df
        self.lbl_stats.config(
            text=f"AT: {at_total} (+{self.kris.bono_at}) | DF: {df_total} (+{self.kris.bono_df})"
        )
        self.lbl_equipo.config(
            text=f"Arma: {self.kris.arma_equipada.nombre} | Armadura: {self.kris.armadura_equipada.nombre}"
        )

        if self._menu_abierto:
            self._refrescar_lista_inventario()

    def mostrar_dialogo(self, texto: str, color: str = TEXTO_BLANCO) -> None:
        self.lbl_dialogo.config(text=texto, fg=color)

    def _refrescar_lista_inventario(self) -> None:
        self.list_inv.delete(0, tk.END)
        for idx, item in enumerate(self.kris.inventario):
            etiqueta = type(item).__name__.upper()
            self.list_inv.insert(tk.END, f"{idx + 1:02d}. [{etiqueta}] {item.nombre}")

    def _alternar_menu_inventario(self) -> None:
        if self._game_over_activo:
            return
        self._menu_abierto = not self._menu_abierto
        if self._menu_abierto:
            self._teclas_activas.clear()
            self._refrescar_lista_inventario()
            self.panel_inventario.place(relx=0.5, rely=0.5, anchor="center")
            self.panel_inventario.lift()
            self.list_inv.focus_set()
        else:
            self.panel_inventario.place_forget()
            self.focus_set()


    # ACCIONES DEL INVENTARIO DE KRIS (POLIMORFISMO)

    def _accion_usar_item(self) -> None:
        sel = self.list_inv.curselection()
        if not sel:
            self.mostrar_dialogo("* Selecciona un ítem de tu mochila primero.", TEXTO_AMARILLO)
            return
        try:
            item = self.kris.inventario[sel[0]]
            mensaje = self.kris.usar_item(sel[0])

            if isinstance(item, Curacion):
                self.reproducir_sonido("swallow")
                self.reproducir_sonido("power")
            elif isinstance(item, Veneno):
                self.reproducir_sonido("swallow")
                self.reproducir_sonido("hurt")
            elif isinstance(item, (Arma, Armadura)):
                self.reproducir_sonido("item")

            self.actualizar_hud()

            if not self.kris.esta_vivo:
                self._alternar_menu_inventario()
                self._activar_game_over(mensaje)
            else:
                self.mostrar_dialogo(mensaje, HP_VERDE)
        except (IndiceInvalidoError, TypeError) as exc:
            self.mostrar_dialogo(f"! {exc}", HP_ROJO)

    def _accion_info_item(self) -> None:
        sel = self.list_inv.curselection()
        if not sel:
            self.mostrar_dialogo("* Selecciona un ítem para inspeccionarlo.", TEXTO_AMARILLO)
            return
        item = self.kris.inventario[sel[0]]
        self.mostrar_dialogo(f"* {item.nombre}: {item.descripcion}", TEXTO_AMARILLO)

    def _accion_tirar_item(self) -> None:
        sel = self.list_inv.curselection()
        if not sel:
            self.mostrar_dialogo("* Selecciona un ítem para descartar.", TEXTO_AMARILLO)
            return
        try:
            item = self.kris.tirar_item(sel[0])
            self.reproducir_sonido("drop")
            self.actualizar_hud()
            self.mostrar_dialogo(f"* Tiraste {item.nombre} al suelo.", TEXTO_GRIS)
        except IndiceInvalidoError as exc:
            self.mostrar_dialogo(f"! {exc}", HP_ROJO)


    # MOVIMIENTO, COLISIONES E INTERACCIÓN EN LA HABITACIÓN

    def _on_key_press(self, event: tk.Event) -> None:
        tecla = event.keysym.lower()

        if self._game_over_activo:
            if tecla in ("z", "return"):
                self._continuar_desde_checkpoint()
            return

        if tecla in ("c", "i"):
            self._alternar_menu_inventario()
            return

        if tecla == "escape" and self._menu_abierto:
            self._alternar_menu_inventario()
            return

        if self._menu_abierto:
            return

        if tecla in ("z", "return"):
            self._verificar_interaccion()
            return

        self._teclas_activas.add(tecla)

    def _on_key_release(self, event: tk.Event) -> None:
        self._teclas_activas.discard(event.keysym.lower())

    def _colisiona(self, nx: int, ny: int) -> bool:
        # Límites de paredes
        if not (30 <= nx <= ANCHO_CANVAS - 30 and 175 <= ny <= ALTO_CANVAS - 45):
            return True
        # Hitbox de Kris (caja de 24x28 alrededor de su centro)
        kx1, ky1, kx2, ky2 = nx - 12, ny - 14, nx + 12, ny + 14
        for ox1, oy1, ox2, oy2 in self.obstaculos:
            if kx1 < ox2 and kx2 > ox1 and ky1 < oy2 and ky2 > oy1:
                return True
        return False

    def _bucle_movimiento(self) -> None:
        if self._game_over_activo:
            self.after(25, self._bucle_movimiento)
            return

        caminando = False
        if not self._menu_abierto and self._teclas_activas:
            dx = 0
            dy = 0
            if "left" in self._teclas_activas or "a" in self._teclas_activas:
                dx -= VELOCIDAD_KRIS
            if "right" in self._teclas_activas or "d" in self._teclas_activas:
                dx += VELOCIDAD_KRIS
            if "up" in self._teclas_activas or "w" in self._teclas_activas:
                dy -= VELOCIDAD_KRIS
            if "down" in self._teclas_activas or "s" in self._teclas_activas:
                dy += VELOCIDAD_KRIS

            if dx != 0 or dy != 0:
                # Hacia dónde mira (en diagonal gana la horizontal)
                if dy < 0:
                    self._direccion = "arriba"
                elif dy > 0:
                    self._direccion = "abajo"
                if dx < 0:
                    self._direccion = "izquierda"
                elif dx > 0:
                    self._direccion = "derecha"

                x_antes, y_antes = self.kris.pos_x, self.kris.pos_y
                nx = self.kris.pos_x + dx
                ny = self.kris.pos_y + dy
                if not self._colisiona(nx, self.kris.pos_y):
                    self.kris.mover_a(nx, self.kris.pos_y)
                if not self._colisiona(self.kris.pos_x, ny):
                    self.kris.mover_a(self.kris.pos_x, ny)
                # Solo anima si de verdad se movió (no si choca contra una pared)
                caminando = (self.kris.pos_x, self.kris.pos_y) != (x_antes, y_antes)

        if caminando:
            self._tick_anim += 1
            if self._tick_anim >= 6:          # cambia de cuadro cada 6 ticks (~150 ms)
                self._tick_anim = 0
                self._frame_anim = (self._frame_anim + 1) % 4
        else:
            self._tick_anim = 0
            self._frame_anim = 0              # cuadro de reposo

        # Solo redibuja si algo cambió
        estado = (self._direccion, self._frame_anim, self.kris.pos_x, self.kris.pos_y)
        if estado != self._ultimo_dibujo:
            self._ultimo_dibujo = estado
            self._dibujar_kris()

        self.after(25, self._bucle_movimiento)

    def _animar_objetos(self) -> None:
        if not self._game_over_activo:
            self._frame_obj += 1
            if self._item_estrella is not None:
                n = SECUENCIA_ESTRELLA[self._frame_obj % len(SECUENCIA_ESTRELLA)]
                img = self._imagenes_cache.get(f"estrella_{n}")
                if img is not None:
                    self.canvas.itemconfigure(self._item_estrella, image=img)
            if self._item_fuego is not None:
                n = SECUENCIA_FUEGO[self._frame_obj % len(SECUENCIA_FUEGO)]
                img = self._imagenes_cache.get(f"fuego_{n}")
                if img is not None:
                    self.canvas.itemconfigure(self._item_fuego, image=img)
        self.after(MS_ANIMACION, self._animar_objetos)
        
    @staticmethod
    def _esta_cerca(kx: int, ky: int, zona: tuple[int, int, int, int], margen: int = 34) -> bool:
        x1, y1, x2, y2 = zona
        return (x1 - margen) <= kx <= (x2 + margen) and (y1 - margen) <= ky <= (y2 + margen)

    def _verificar_interaccion(self) -> None:
        kx, ky = self.kris.pos_x, self.kris.pos_y

        if self._esta_cerca(kx, ky, self.zona_estrella):
            self.habitacion.activar_checkpoint(kx, ky)
            self.reproducir_sonido("save")
            self.mostrar_dialogo(
                "* El poder de la programación orientada a objetos brilla dentro de ti. ¡Partida guardada en checkpoint.txt!",
                TEXTO_AMARILLO,
            )
        elif self._esta_cerca(kx, ky, self.zona_baul):
            self._teclas_activas.clear()
            self.reproducir_sonido("item")
            VentanaBaul(self, self.habitacion)
        elif self._esta_cerca(kx, ky, self.zona_debug):
            self._teclas_activas.clear()
            self.reproducir_sonido("item")
            VentanaDebug(self, self.habitacion)
        else:
            self.mostrar_dialogo("* No hay nada con qué interactuar aquí. Acércate a la Estrella, el Baúl o la Mesa.")


    # PANTALLA DE GAME OVER Y RESTAURACIÓN IN-PLACE DESDE CHECKPOINT

    def _activar_game_over(self, mensaje_muerte: str) -> None:
        self._game_over_activo = True
        self._teclas_activas.clear()
        self.reproducir_sonido("break")

        if AUDIO_DISPONIBLE and self._ruta_musica_derrota is not None:
            try:
                mixer.music.load(str(self._ruta_musica_derrota))
                mixer.music.set_volume(0.45)
                mixer.music.play(-1)
            except Exception:
                pass

        self.canvas.delete("all")
        self.canvas.configure(bg=BG_NEGRO)

        cx, cy = ANCHO_CANVAS // 2, ALTO_CANVAS // 2
        # Corazón partido rojo (Soul)
        self.canvas.create_polygon(
            cx - 26, cy - 65, cx - 10, cy - 80, cx - 4, cy - 60, cx - 14, cy - 42,
            fill=SOUL_ROJO, outline="", tags="gameover"
        )
        self.canvas.create_polygon(
            cx + 26, cy - 65, cx + 10, cy - 80, cx + 4, cy - 60, cx + 14, cy - 42,
            fill=SOUL_ROJO, outline="", tags="gameover"
        )

        self.canvas.create_text(
            cx, cy - 10, text="GAME OVER", fill=TEXTO_BLANCO, font=("Consolas", 26, "bold"), tags="gameover"
        )
        self.canvas.create_text(
            cx, cy + 30, text=mensaje_muerte, fill=TEXTO_AMARILLO, font=FUENTE_TITULO, tags="gameover"
        )

        self.btn_continue = tk.Button(
            self.canvas,
            text="CONTINUE (Volver al Checkpoint)",
            command=self._continuar_desde_checkpoint,
            bg=BG_PANEL,
            fg=TEXTO_AMARILLO,
            font=FUENTE_TITULO,
            bd=2,
            relief="ridge",
            padx=12,
            pady=4,
        )
        self.canvas.create_window(cx - 140, cy + 85, window=self.btn_continue, tags="gameover")

        self.btn_salir = tk.Button(
            self.canvas,
            text="GIVE UP",
            command=self.destroy,
            bg=BG_PANEL,
            fg=TEXTO_GRIS,
            font=FUENTE_TITULO,
            bd=2,
            relief="ridge",
            padx=12,
            pady=4,
        )
        self.canvas.create_window(cx + 155, cy + 85, window=self.btn_salir, tags="gameover")
        self.mostrar_dialogo("* Tu determinación aún no termina... Presiona CONTINUE o [Z].", HP_ROJO)

    def _continuar_desde_checkpoint(self) -> None:
        try:
            self.habitacion.restaurar_desde_checkpoint()
        except PersistenciaError as exc:
            messagebox.showerror("Error de Checkpoint", str(exc))
            return

        if AUDIO_DISPONIBLE:
            try:
                mixer.music.stop()
            except Exception:
                pass
        self._reproducir_musica_fondo()

        self.canvas.delete("gameover")
        self.reproducir_sonido("power")
        self._game_over_activo = False
        self.canvas.configure(bg="#111122")
        self._dibujar_escena()
        self.actualizar_hud()
        self.mostrar_dialogo(
            "* Regresaste al último punto de guardado. Las recetas del Catálogo DEBUG siguen intactas.",
            HP_VERDE,
        )
        self.focus_set()


if __name__ == "__main__":
    app = JuegoDeltaruneApp()
    app.mainloop()