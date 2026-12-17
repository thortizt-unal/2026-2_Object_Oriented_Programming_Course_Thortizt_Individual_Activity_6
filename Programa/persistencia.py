from __future__ import annotations
import json
import os
from pathlib import Path
import shutil

from dominio import (
    Arma,
    Armadura,
    CatalogoDEBUG,
    Curacion,
    Habitacion,
    IRepositorioEstado,
    Item,
    PersistenciaError,
    Veneno,
)


class RepositorioArchivoJSON(IRepositorioEstado):
    """Implementación en JSON (.txt) con respaldo .bak y creación automática."""

    def __init__(
        self,
        ruta_checkpoint: str | Path | None = None,
        ruta_catalogo: str | Path | None = None,
    ) -> None:
        base_dir = Path(__file__).resolve().parent
        self._ruta_checkpoint: Path = (
            Path(ruta_checkpoint) if ruta_checkpoint else base_dir / "checkpoint.txt"
        )
        self._ruta_catalogo: Path = (
            Path(ruta_catalogo) if ruta_catalogo else base_dir / "catalogo_debug.txt"
        )

    @property
    def ruta_checkpoint(self) -> str:
        return str(self._ruta_checkpoint)

    @property
    def ruta_catalogo(self) -> str:
        return str(self._ruta_catalogo)

    @staticmethod
    def _ruta_backup(ruta: Path) -> Path:
        return Path(f"{ruta}.bak")

    def _escribir_atomico(self, ruta: Path, payload: dict) -> None:
        """Respalda el archivo previo en .bak y escribe vía temporal para evitar corrupción."""
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if ruta.exists():
            shutil.copy2(ruta, self._ruta_backup(ruta))

        ruta_tmp = Path(f"{ruta}.tmp")
        with open(ruta_tmp, "w", encoding="utf-8") as archivo:
            json.dump(payload, archivo, indent=2, ensure_ascii=False)
        os.replace(ruta_tmp, ruta)

    def _leer_con_respaldo(self, ruta: Path) -> dict:
        """Lee el archivo principal; si falta o está corrupto, cae al .bak y lo repara."""
        backup = self._ruta_backup(ruta)
        errores: list[str] = []

        for candidato, es_backup in ((ruta, False), (backup, True)):
            if not candidato.exists():
                errores.append(f"No existe '{candidato}'.")
                continue
            try:
                with open(candidato, "r", encoding="utf-8") as archivo:
                    data = json.load(archivo)
                if not isinstance(data, dict):
                    raise PersistenciaError(f"El contenido de '{candidato}' no es un objeto JSON.")
                if es_backup:
                    self._escribir_atomico(ruta, data)
                return data
            except (OSError, json.JSONDecodeError, PersistenciaError) as exc:
                errores.append(f"Fallo leyendo '{candidato}': {exc}")

        raise PersistenciaError(" | ".join(errores))

    # -----------------------------------------------------------------
    # CONTRATO DE IRepositorioEstado
    # -----------------------------------------------------------------
    def guardar_checkpoint(self, habitacion: Habitacion) -> None:
        self._escribir_atomico(self._ruta_checkpoint, habitacion.diccionario())

    def cargar_checkpoint(self) -> dict:
        try:
            data = self._leer_con_respaldo(self._ruta_checkpoint)
            if "kris" not in data or "baul" not in data:
                raise PersistenciaError(
                    "El checkpoint guardado no contiene las secciones 'kris' y 'baul'."
                )
            return data
        except PersistenciaError:
            # Si faltan tanto el .txt como el .bak, regenera un estado base automáticamente
            estado_inicial = self._checkpoint_por_defecto()
            self._escribir_atomico(self._ruta_checkpoint, estado_inicial)
            return estado_inicial

    def guardar_catalogo(self, catalogo: CatalogoDEBUG) -> None:
        self._escribir_atomico(self._ruta_catalogo, catalogo.diccionario())

    def cargar_catalogo(self) -> list[Item]:
        try:
            data = self._leer_con_respaldo(self._ruta_catalogo)
            raw_recetas = data.get("recetas")
            if not isinstance(raw_recetas, list):
                raise PersistenciaError("La clave 'recetas' debe ser una lista.")
            return [Item.desde_diccionario(raw) for raw in raw_recetas]
        except PersistenciaError:
            recetas_base = self._recetas_por_defecto()
            self._escribir_atomico(
                self._ruta_catalogo,
                {"recetas": [item.diccionario() for item in recetas_base]},
            )
            return recetas_base

    # -----------------------------------------------------------------
    # VALORES POR DEFECTO Y ARRANQUE
    # -----------------------------------------------------------------
    @staticmethod
    def _checkpoint_por_defecto(spawn_x: int = 100, spawn_y: int = 100) -> dict:
        return Habitacion("Castle Town", spawn_x=spawn_x, spawn_y=spawn_y).diccionario()

    @staticmethod
    def _recetas_por_defecto() -> list[Item]:
        """Plantillas base de Deltarune para poblar la Mesa de Debug en el primer arranque."""
        return [
            Curacion("Darkburger", "Una hamburguesa misteriosa. Restaura 15 HP.", "darkburger.png", 15),
            Curacion("CD Bagel", "Un bagel brillante. Restaura 20 HP.", "cd_bagel.png", 20),
            Veneno(
                "Battery Acid",
                "Ácido de batería de Queen. NO beber.",
                "battery_acid.png",
                99,
                "Bebiste ácido de batería... El juego ha terminado.",
            ),
            Arma("Spooky Sword", "Espada oscura ligeramente inquietante.", "spooky_sword.png", 2),
            Arma("Bounce Blade", "Hoja rosada que rebota al golpear.", "bounce_blade.png", 3),
            Armadura("Amber Card", "Tarjeta brillante que sube la defensa.", "amber_card.png", 1),
            Armadura("Dice Brace", "Brazalete con dados que dicen 'WIN'.", "dice_brace.png", 2),
        ]

    def inicializar_habitacion(self, habitacion: Habitacion) -> None:
        """Carga catálogo y checkpoint al iniciar; regenera si faltan o están corruptos."""
        for receta in self.cargar_catalogo():
            habitacion.catalogo.registrar_receta(receta, persistir=False)

        if not self._ruta_checkpoint.exists() and not self._ruta_backup(self._ruta_checkpoint).exists():
            self.guardar_checkpoint(habitacion)

        try:
            habitacion.restaurar_desde_checkpoint()
        except PersistenciaError:
            self.guardar_checkpoint(habitacion)
            habitacion.restaurar_desde_checkpoint()

if __name__ == "__main__":
    archivos_prueba = (
        "test_checkpoint.txt",
        "test_checkpoint.txt.bak",
        "test_catalogo.txt",
        "test_catalogo.txt.bak",
    )
    for f in archivos_prueba:
        Path(f).unlink(missing_ok=True)

    # 1. Arranque limpio sin archivos previos -> los crea automáticamente
    repo = RepositorioArchivoJSON("test_checkpoint.txt", "test_catalogo.txt")
    sala = Habitacion("Castle Town", spawn_x=150, spawn_y=200, repositorio=repo)
    repo.inicializar_habitacion(sala)
    assert Path("test_checkpoint.txt").exists()
    assert Path("test_catalogo.txt").exists()

    # 2. Dos guardados consecutivos para probar rotación .bak al corromper el principal
    sala.catalogo.instanciar_a_inventario("Darkburger", sala.kris)
    sala.activar_checkpoint(220, 310)  # Guardado 1 (quedará en .bak)

    sala.catalogo.instanciar_a_inventario("CD Bagel", sala.kris)
    sala.activar_checkpoint(260, 350)  # Guardado 2 (principal)

    Path("test_checkpoint.txt").write_text("{corrupto!!!", encoding="utf-8")
    sala.kris.aplicar_dano(19)
    sala.restaurar_desde_checkpoint()

    assert sala.kris.vida == 20
    assert (sala.kris.pos_x, sala.kris.pos_y) == (220, 310)
    assert [i.nombre for i in sala.kris.inventario] == ["Darkburger"]

    # 3. Borrado total en caliente -> regenera checkpoint base sin crashear
    for f in archivos_prueba:
        Path(f).unlink(missing_ok=True)
    sala.kris.aplicar_dano(15)
    sala.restaurar_desde_checkpoint()
    assert sala.kris.vida == 20
    assert Path("test_checkpoint.txt").exists()

    for f in archivos_prueba:
        Path(f).unlink(missing_ok=True)
    print("Persistencia OK (creación automática, .bak y recuperación verificados).")