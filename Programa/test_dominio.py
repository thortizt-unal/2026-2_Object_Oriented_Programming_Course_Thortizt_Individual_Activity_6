import copy
import unittest

from dominio import (
    Arma,
    Armadura,
    Baul,
    BaulLlenoError,
    CatalogoDEBUG,
    Curacion,
    Habitacion,
    IRepositorioEstado,
    IndiceInvalidoError,
    InventarioLlenoError,
    Item,
    ItemDuplicadoError,
    Kris,
    PersistenciaError,
    Veneno,
)


class RepositorioMemoria(IRepositorioEstado):
    """Stub en memoria para probar el contrato de checkpoint y catálogo sin disco."""

    def __init__(self) -> None:
        self.checkpoint_guardado: dict | None = None
        self.catalogo_guardado: list[dict] = []
        self.veces_guardado_catalogo: int = 0

    def guardar_checkpoint(self, habitacion: Habitacion) -> None:
        self.checkpoint_guardado = copy.deepcopy(habitacion.diccionario())

    def cargar_checkpoint(self) -> dict:
        if self.checkpoint_guardado is None:
            raise PersistenciaError("No hay ningún checkpoint guardado.")
        return copy.deepcopy(self.checkpoint_guardado)

    def guardar_catalogo(self, catalogo: CatalogoDEBUG) -> None:
        self.catalogo_guardado = copy.deepcopy(catalogo.diccionario()["recetas"])
        self.veces_guardado_catalogo += 1

    def cargar_catalogo(self) -> list[Item]:
        return [Item.desde_diccionario(raw) for raw in self.catalogo_guardado]


class TestDominioDeltarune(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = RepositorioMemoria()
        self.habitacion = Habitacion("Castle Town", spawn_x=120, spawn_y=240, repositorio=self.repo)
        self.kris = self.habitacion.kris
        self.baul = self.habitacion.baul
        self.catalogo = self.habitacion.catalogo

    # -----------------------------------------------------------------
    # 1. VALIDACIONES DE CONSTRUCCIÓN Y SERIALIZACIÓN
    # -----------------------------------------------------------------
    def test_validaciones_creacion_items(self) -> None:
        with self.assertRaises(ValueError):
            Curacion("   ", "Nombre vacío", "x.png", 10)
        with self.assertRaises(ValueError):
            Curacion("Poción Rota", "Cura cero", "x.png", 0)
        with self.assertRaises(ValueError):
            Veneno("Veneno Negativo", "Daño negativo", "x.png", -5)

        # Equipo con stat negativo (ej. ítem maldito) sí debe permitirse
        maldito = Arma("Broken Sword", "Resta ataque", "broken.png", -2)
        self.assertEqual(maldito.bono_stat, -2)

    def test_serializacion_y_corrupcion_datos(self) -> None:
        items = [
            Curacion("Darkburger", "Restaura 70 HP", "burger.png", 70),
            Veneno("Glowshard?", "Sabe raro", "shard.png", 99, "Brillaste demasiado..."),
            Arma("Spooky Sword", "Espada oscura", "spooky.png", 2),
            Armadura("Amber Card", "Defensa extra", "amber.png", 1),
        ]
        for original in items:
            reconstruido = Item.desde_diccionario(original.diccionario())
            self.assertEqual(type(reconstruido), type(original))
            self.assertEqual(reconstruido.diccionario(), original.diccionario())

        # Casos corruptos al leer JSON
        for payload_invalido in [
            "no_es_dict",
            {"nombre": "SinTipo"},
            {"tipo": "ClaseInventada", "nombre": "X"},
            {"tipo": "Curacion", "nombre": "SinPts"},
            {"tipo": "Arma", "nombre": "StatTexto", "bono_stat": "abc"},
        ]:
            with self.assertRaises(PersistenciaError):
                Item.desde_diccionario(payload_invalido)  # type: ignore[arg-type]

    # -----------------------------------------------------------------
    # 2. POLIMORFISMO, TEMPLATE METHOD Y SHIFT DE ÍNDICES
    # -----------------------------------------------------------------
    def test_consumibles_curacion_tope_y_desplazamiento_indices(self) -> None:
        self.kris.aplicar_dano(12)  # Vida queda en 8/20
        self.assertEqual(self.kris.vida, 8)
        self.assertEqual(self.kris.vida_actual, "8/20")

        self.kris.agregar_item(Curacion("Dark Candy", "Cura 40", "candy.png", 40))
        self.kris.agregar_item(Arma("Wood Blade", "Espada", "wood.png", 1))

        msg = self.kris.usar_item(0)
        self.assertIn("HP al máximo", msg)
        self.assertEqual(self.kris.vida, 20)  # No pasa de VIDA_MAX
        # Al consumirse el índice 0, Wood Blade debe correr al índice 0
        self.assertEqual(len(self.kris.inventario), 1)
        self.assertEqual(self.kris.inventario[0].nombre, "Wood Blade")

    def test_intercambio_equipables_en_mismo_slot(self) -> None:
        self.assertEqual(self.kris.arma_equipada.nombre, "Pencil")
        self.assertEqual(self.kris.bono_at, 0)

        self.kris.agregar_item(Arma("Spooky Sword", "Filo oscuro", "spooky.png", 2))
        self.kris.agregar_item(Armadura("Amber Card", "Tarjeta ámbar", "amber.png", 1))

        self.kris.usar_item(0)
        self.assertEqual(self.kris.arma_equipada.nombre, "Spooky Sword")
        self.assertEqual(self.kris.bono_at, 2)
        # El Pencil anterior debe quedar exactamente en el slot 0
        self.assertEqual(self.kris.inventario[0].nombre, "Pencil")

        self.kris.usar_item(1)
        self.assertEqual(self.kris.armadura_equipada.nombre, "Amber Card")
        self.assertEqual(self.kris.bono_df, 1)
        self.assertEqual(self.kris.inventario[1].nombre, "Bandage")

        # Intentar equipar una armadura como arma debe fallar
        with self.assertRaises(TypeError):
            self.kris.intercambiar_arma(1)

    # -----------------------------------------------------------------
    # 3. CAPACIDADES MÁXIMAS, ÍNDICES NEGATIVOS Y ATOMICIDAD
    # -----------------------------------------------------------------
    def test_limites_capacidad_e_indices_invalidos(self) -> None:
        # Índices fuera de rango (incluyendo -1, que en Python normal no fallaría)
        for bad_idx in [-1, 0, 5]:
            with self.assertRaises(IndiceInvalidoError):
                self.kris.usar_item(bad_idx)
            with self.assertRaises(IndiceInvalidoError):
                self.kris.tirar_item(bad_idx)

        # Llenar los 12 slots de Kris
        for i in range(12):
            self.kris.agregar_item(Curacion(f"Candy {i}", "D", "c.png", 5))
        with self.assertRaises(InventarioLlenoError):
            self.kris.agregar_item(Curacion("Candy 13", "D", "c.png", 5))

        # Llenar los 24 slots del Baúl
        for i in range(24):
            self.baul.agregar_item(Curacion(f"Stored {i}", "D", "c.png", 5))
        with self.assertRaises(BaulLlenoError):
            self.baul.agregar_item(Curacion("Stored 25", "D", "c.png", 5))

    def test_atomicidad_transferencia_kris_baul(self) -> None:
        # 1. Baúl lleno (24/24) y Kris con 1 ítem: Kris NO debe perder su ítem al fallar
        for i in range(24):
            self.baul.agregar_item(Curacion(f"B{i}", "D", "c.png", 5))
        self.kris.agregar_item(Arma("Mecha Saber", "Sable", "saber.png", 4))

        with self.assertRaises(BaulLlenoError):
            self.baul.guardar_desde_kris(self.kris, 0)
        self.assertEqual(len(self.kris.inventario), 1)
        self.assertEqual(self.kris.inventario[0].nombre, "Mecha Saber")

        # 2. Kris lleno (12/12) y Baúl con ítems: Baúl NO debe perder su ítem al fallar
        for i in range(11):
            self.kris.agregar_item(Curacion(f"K{i}", "D", "c.png", 5))
        self.assertEqual(len(self.kris.inventario), 12)

        with self.assertRaises(InventarioLlenoError):
            self.baul.retirar_hacia_kris(self.kris, 0)
        self.assertEqual(len(self.baul.items_guardados), 24)

        # 3. Índice inválido al transferir no muta ninguno de los dos contenedores
        with self.assertRaises(IndiceInvalidoError):
            self.baul.retirar_hacia_kris(self.kris, -1)
        with self.assertRaises(IndiceInvalidoError):
            self.baul.guardar_desde_kris(self.kris, 99)

    # -----------------------------------------------------------------
    # 4. CATÁLOGO DEBUG: DUPLICADOS Y COPIAS INDEPENDIENTES
    # -----------------------------------------------------------------
    def test_catalogo_duplicados_y_aislamiento_instancias(self) -> None:
        burger = Curacion("Darkburger", "Burger", "burger.png", 70)
        self.catalogo.registrar_receta(burger)
        self.assertEqual(self.repo.veces_guardado_catalogo, 1)

        # Mismo nombre con distinta capitalización o espacios debe bloquearse
        with self.assertRaises(ItemDuplicadoError):
            self.catalogo.registrar_receta(
                Curacion("  darkburger  ", "Copia", "burger.png", 10)
            )

        # Instanciar 3 veces el mismo ítem debe crear 3 objetos distintos en RAM
        c1 = self.catalogo.instanciar_a_inventario("DARKBURGER", self.kris)
        c2 = self.catalogo.instanciar_a_inventario("darkburger", self.kris)
        c3 = self.catalogo.instanciar_a_baul("Darkburger", self.baul)

        self.assertIsNot(c1, c2)
        self.assertIsNot(c1, c3)
        self.assertEqual(len(self.kris.inventario), 2)
        self.assertEqual(len(self.baul.items_guardados), 1)

    # -----------------------------------------------------------------
    # 5. FLUJO COMPLETO DE CHECKPOINT Y MUERTE POR VENENO
    # -----------------------------------------------------------------
    def test_checkpoint_muerte_por_veneno_y_restauracion_in_place(self) -> None:
        # Paso 1: Registrar receta inicial y preparar estado antes de guardar
        self.catalogo.registrar_receta(Curacion("CD Bagel", "Cura 80", "bagel.png", 80))
        self.catalogo.instanciar_a_inventario("CD Bagel", self.kris)
        self.kris.agregar_item(Arma("Bounce Blade", "Espada", "bounce.png", 2))
        self.kris.usar_item(1)  # Equipa Bounce Blade, deja Pencil en slot 1
        self.kris.aplicar_dano(5)  # Queda con 15/20 HP

        # Tocar la estrella amarilla en (300, 410)
        self.habitacion.activar_checkpoint(300, 410)
        self.assertEqual((self.kris.pos_x, self.kris.pos_y), (300, 410))

        # Paso 2: Acciones DESPUÉS del checkpoint (crear veneno, mover ítems, morir)
        veneno = Veneno("Battery Acid", "No beber", "acid.png", 50, "Te volviste batería...")
        self.catalogo.registrar_receta(veneno)  # Se persiste al instante en el catálogo
        self.catalogo.instanciar_a_inventario("Battery Acid", self.kris)
        self.baul.guardar_desde_kris(self.kris, 0)  # Guarda CD Bagel en baúl
        self.kris.mover_a(999, 999)

        # Kris toma el veneno (ahora en índice 1 tras mover CD Bagel) y muere
        msg_muerte = self.kris.usar_item(1)
        self.assertEqual(msg_muerte, "Te volviste batería...")
        self.assertEqual(self.kris.vida, 0)
        self.assertFalse(self.kris.esta_vivo)

        # Paso 3: CONTINUE tras Game Over -> restauración in-place
        id_habitacion_antes = id(self.habitacion)
        self.habitacion.restaurar_desde_checkpoint()

        # Misma instancia de Habitacion
        self.assertEqual(id(self.habitacion), id_habitacion_antes)
        # Kris vuelve exacto al punto de la estrella
        self.assertTrue(self.kris.esta_vivo)
        self.assertEqual(self.kris.vida, 15)
        self.assertEqual((self.kris.pos_x, self.kris.pos_y), (300, 410))
        self.assertEqual(self.kris.arma_equipada.nombre, "Bounce Blade")
        self.assertEqual([i.nombre for i in self.kris.inventario], ["CD Bagel", "Pencil"])
        # Baúl vuelve a estar vacío
        self.assertEqual(len(self.baul.items_guardados), 0)
        # El catálogo NO se borra al morir: Battery Acid sigue disponible
        nombres_recetas = [r.nombre for r in self.catalogo.listar_recetas()]
        self.assertIn("Battery Acid", nombres_recetas)


if __name__ == "__main__":
    unittest.main(verbosity=2)