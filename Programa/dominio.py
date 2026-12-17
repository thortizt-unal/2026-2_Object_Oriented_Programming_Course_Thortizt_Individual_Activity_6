from __future__ import annotations
from abc import ABC, abstractmethod
import copy
from typing import Optional

#Gestor de errores

class InventarioLlenoError(Exception):
    """Se lanza cuando Kris intenta superar los 12 slots de su inventario."""
    
class BaulLlenoError(Exception):
    """Se lanza cuando el baúl intenta superar su capacidad máxima de 24 ítems."""

class IndiceInvalidoError(Exception):
    """Se lanza al acceder a una posición inexistente en el inventario o el baúl."""

class ItemDuplicadoError(Exception):
    """Se lanza al registrar en el catálogo una receta con un nombre ya existente."""

class PersistenciaError(Exception):
    """Se lanza cuando los datos cargados desde almacenamiento están corruptos o incompletos."""    
#Dominio de los items
class Item(ABC):
    def __init__(self, nombre: str, descripcion: str, id_sprite: str) -> None:
        if not nombre or not nombre.strip():
            raise ValueError("El nombre del ítem no puede estar vacío.")
        self._nombre: str = nombre.strip()
        self._descripcion: str = descripcion.strip()
        self._id_sprite: str = id_sprite.strip()
    
    @property
    def nombre(self) -> str:
        return self._nombre

    @property
    def descripcion(self) -> str:
        return self._descripcion

    @property
    def id_sprite(self) -> str:
        return self._id_sprite
    
    @abstractmethod
    def uso(self, kris: Kris, indice: int)->str:
        """Ejecuta el comportamiento polimórfico del ítem al usarlo."""
    
    @abstractmethod
    def diccionario(self)->dict:
        """Serializa el ítem a un diccionario listo para JSON."""
        
    @classmethod
    def desde_diccionario(cls, data:dict)->Item:
        """Reconstruye la subclase concreta de Item a partir de un diccionario."""
        if not isinstance(data, dict) or "tipo" not in data:
            raise PersistenciaError("Estructura de ítem inválida en los datos guardados.")
        
        tipo = data["tipo"]
        try:
            nombre = data["nombre"]
            descripcion= data.get("descripcion","")
            id_sprite = data.get("id_sprite", "default.png")
            
            if tipo == "Curacion":
                return Curacion(nombre, descripcion, id_sprite, int(data["pts_curacion"]))
            if tipo == "Veneno":
                return Veneno(
                    nombre,
                    descripcion,
                    id_sprite,
                    int(data["pts_dano"]),
                    data.get("mensaje_muerte", "Has caído ante el veneno..."),
                )
            if tipo=="Arma":
                return Arma(nombre, descripcion, id_sprite, int(data["bono_stat"]))
            if tipo == "Armadura":
                return Armadura(nombre, descripcion, id_sprite, int(data["bono_stat"]))
        except (KeyError, ValueError, TypeError) as exc:
            raise PersistenciaError(f"Error al reconstruir el ítem '{data}': {exc}") from exc
        raise PersistenciaError(f"Tipo de ítem desconocido: '{tipo}'.")

class Consumible(Item, ABC):
    """Template Method: aplica el efecto específico y consume el ítem del inventario."""
    
    def uso(self, kris:Kris, indice:int)->str:
        mensaje = self._aplicar_efecto(kris)
        kris.tirar_item(indice)
        return mensaje
    
    @abstractmethod
    def _aplicar_efecto(self, kris:Kris)->str:
        """Define el efecto específico de cada consumible sobre Kris."""

class Curacion(Consumible):
    def __init__(
        self, nombre: str, descripcion: str, id_sprite: str, pts_curacion: int
    ) -> None:
        super().__init__(nombre, descripcion, id_sprite)
        if pts_curacion <= 0:
            raise ValueError("Los puntos de curación deben ser mayores a 0.")
        self._pts_curacion: int = pts_curacion
    
    @property 
    def pts_curacion(self)->int:
        return self._pts_curacion
    
    def _aplicar_efecto(self, kris:Kris)->str:
        curado = kris.recibir_curacion(self._pts_curacion)
        if kris.vida == kris.VIDA_MAX:
            return f"* Usaste {self._nombre}. ¡HP al máximo! ({kris.vida_actual})"
        return f"* Usaste {self._nombre}. Recuperaste {curado} HP. ({kris.vida_actual})"
    
    def diccionario(self) -> dict:
        return {
            "tipo": "Curacion",
            "nombre": self._nombre,
            "descripcion": self._descripcion,
            "id_sprite": self._id_sprite,
            "pts_curacion": self._pts_curacion,
        }
class Veneno(Consumible):
        def __init__(
            self,
            nombre: str,
            descripcion: str,
            id_sprite: str,
            pts_dano: int,
            mensaje_muerte: str = "Tu alma se ha quebrado...",
        ) -> None:
            super().__init__(nombre, descripcion, id_sprite)
            if pts_dano <= 0:
                raise ValueError("Los puntos de daño del veneno deben ser mayores a 0.")
            self._pts_dano: int = pts_dano
            self._mensaje_muerte: str = mensaje_muerte

        @property
        def pts_dano(self) -> int:
            return self._pts_dano

        @property
        def mensaje_muerte(self) -> str:
            return self._mensaje_muerte

        def _aplicar_efecto(self, kris: Kris) -> str:
            kris.aplicar_dano(self._pts_dano)
            if not kris.esta_vivo:
                return self._mensaje_muerte
            return f"* Consumiste {self._nombre}... Perdiste {self._pts_dano} HP. ({kris.vida_actual})"

        def diccionario(self) -> dict:
            return {
                "tipo": "Veneno",
                "nombre": self._nombre,
                "descripcion": self._descripcion,
                "id_sprite": self._id_sprite,
                "pts_dano": self._pts_dano,
                "mensaje_muerte": self._mensaje_muerte,
            }    
            
class Equipable(Item, ABC):
    def __init__(
        self, nombre: str, descripcion: str, id_sprite: str, bono_stat: int
    ) -> None:
        super().__init__(nombre, descripcion, id_sprite)
        self._bono_stat: int = bono_stat
    @property
    def bono_stat(self)->int:
        return self._bono_stat
    
class Arma(Equipable):
    def uso(self, kris: Kris, indice: int) -> str:
        anterior = kris.arma_equipada.nombre
        kris.intercambiar_arma(indice)
        return f"* Equipaste {self._nombre} (AT +{self._bono_stat}). Guardaste {anterior}."

    def diccionario(self) -> dict:
        return {
            "tipo": "Arma",
            "nombre": self._nombre,
            "descripcion": self._descripcion,
            "id_sprite": self._id_sprite,
            "bono_stat": self._bono_stat,
        }


class Armadura(Equipable):
    def uso(self, kris: Kris, indice: int) -> str:
        anterior = kris.armadura_equipada.nombre
        kris.intercambiar_armadura(indice)
        return f"* Equipaste {self._nombre} (DF +{self._bono_stat}). Guardaste {anterior}."

    def diccionario(self) -> dict:
        return {
            "tipo": "Armadura",
            "nombre": self._nombre,
            "descripcion": self._descripcion,
            "id_sprite": self._id_sprite,
            "bono_stat": self._bono_stat,
        }
   
#Dominio de las entidades del mundo

class Kris:
    DF_BASE: int = 2
    AT_BASE: int = 10
    EXP: int = 0
    LV: int = 1
    MONEY: int = 2
    VIDA_MAX: int = 20
    CAPACIDAD_INVENTARIO: int = 12
    
    ## Esta parte de aqui no implica que se inicie en None, sino que es mas por la manera en como construi el constructor arriba 
    def __init__(self, pos_x=100, pos_y=100, arma_equipada: Optional[Arma] = None, armadura_equipada: Optional[Armadura]=None)->None:
        self._vida: int = self.VIDA_MAX
        self._pos_x: int = pos_x
        self._pos_y: int = pos_y
        self._arma_equipada: Arma = arma_equipada or Arma(
            "Pencil", "Un lápiz común. Bueno para hacer tareas.", "pencil.png", 0
        )
        self._armadura_equipada: Armadura = armadura_equipada or Armadura(
            "Bandage", "Una curita ya usada varias veces.", "bandage.png", 0
        )
        self._inventario: list[Item] = []
    @property
    def vida(self) -> int:
        return self._vida

    @property
    def vida_actual(self) -> str:
        return f"{self._vida}/{self.VIDA_MAX}"

    @property
    def esta_vivo(self) -> bool:
        return self._vida > 0

    @property
    def pos_x(self) -> int:
        return self._pos_x

    @property
    def pos_y(self) -> int:
        return self._pos_y

    @property
    def arma_equipada(self) -> Arma:
        return self._arma_equipada

    @property
    def armadura_equipada(self) -> Armadura:
        return self._armadura_equipada

    @property
    def bono_at(self) -> int:
        return self._arma_equipada.bono_stat

    @property
    def bono_df(self) -> int:
        return self._armadura_equipada.bono_stat

    @property
    def inventario(self) -> list[Item]:
        return list(self._inventario)
    
    def _validar_indice(self, indice:int)->None:
        if not (0 <= indice < len(self._inventario)):
            raise IndiceInvalidoError(
                f"El slot {indice} no existe en el inventario de Kris."
            )
    
    def mover_a(self, x: int, y: int) -> None:
        self._pos_x = x
        self._pos_y = y
        
    def agregar_item(self, item: Item) -> None:
        if len(self._inventario) >= self.CAPACIDAD_INVENTARIO:
            raise InventarioLlenoError(
                "El inventario de Kris está lleno (máximo 12 ítems)."
            )
        self._inventario.append(item)
    
    def tirar_item(self, indice: int) -> Item:
        self._validar_indice(indice)
        return self._inventario.pop(indice)

    def usar_item(self, indice: int) -> str:
        self._validar_indice(indice)
        item = self._inventario[indice]
        return item.uso(self, indice)

    def intercambiar_arma(self, indice: int) -> None:
        self._validar_indice(indice)
        item = self._inventario[indice]
        if not isinstance(item, Arma):
            raise TypeError(f"'{item.nombre}' no es un arma equipable.")
        arma_anterior = self._arma_equipada
        self._arma_equipada = item
        self._inventario[indice] = arma_anterior    
     
    def intercambiar_armadura(self, indice: int) -> None:
        self._validar_indice(indice)
        item = self._inventario[indice]
        if not isinstance(item, Armadura):
            raise TypeError(f"'{item.nombre}' no es una armadura equipable.")
        armadura_anterior = self._armadura_equipada
        self._armadura_equipada = item
        self._inventario[indice] = armadura_anterior

    def recibir_curacion(self, cantidad: int) -> int:
        if cantidad < 0:
            raise ValueError("La curación no puede ser negativa.")
        vida_previa = self._vida
        self._vida = min(self.VIDA_MAX, self._vida + cantidad)
        return self._vida - vida_previa    
       
    def aplicar_dano(self, dano: int) -> None:
        if dano < 0:
            raise ValueError("El daño no puede ser negativo.")
        self._vida = max(0, self._vida - dano)

    def diccionario(self) -> dict:
        return {
            "vida": self._vida,
            "pos_x": self._pos_x,
            "pos_y": self._pos_y,
            "arma_equipada": self._arma_equipada.diccionario(),
            "armadura_equipada": self._armadura_equipada.diccionario(),
            "inventario": [item.diccionario() for item in self._inventario],
        }    
        
    # En Kris:
    def restaurar_estado(self, data: dict) -> None:
        if not isinstance(data, dict):
            raise PersistenciaError("Los datos de Kris deben ser un diccionario.")
        try:
            arma = Item.desde_diccionario(data["arma_equipada"])
            armadura = Item.desde_diccionario(data["armadura_equipada"])
            if not isinstance(arma, Arma) or not isinstance(armadura, Armadura):
                raise PersistenciaError("El equipo guardado no corresponde a Arma/Armadura.")

            raw_inventario = data.get("inventario", [])
            if not isinstance(raw_inventario, list):
                raise PersistenciaError("El inventario guardado debe ser una lista.")

            items_nuevos = [
                Item.desde_diccionario(raw) for raw in raw_inventario
            ]
            if len(items_nuevos) > self.CAPACIDAD_INVENTARIO:
                raise PersistenciaError("El inventario guardado excede los 12 slots.")

            vida_guardada = int(data["vida"])
            self._vida = max(1, min(self.VIDA_MAX, vida_guardada))
            self._pos_x = int(data["pos_x"])
            self._pos_y = int(data["pos_y"])
            self._arma_equipada = arma
            self._armadura_equipada = armadura
            self._inventario = items_nuevos
        except (KeyError, ValueError, TypeError) as exc:
            raise PersistenciaError(f"Datos corruptos en Kris: {exc}") from exc
class Baul:
    def __init__(self, capacidad_max: int = 24) -> None:
        self._capacidad_max: int = capacidad_max
        self._items_guardados: list[Item] = []

    @property
    def capacidad_max(self) -> int:
        return self._capacidad_max

    @property
    def items_guardados(self) -> list[Item]:
        return list(self._items_guardados)

    def agregar_item(self, item: Item) -> None:
        if len(self._items_guardados) >= self._capacidad_max:
            raise BaulLlenoError(
                f"El baúl está lleno (máximo {self._capacidad_max} ítems)."
            )
        self._items_guardados.append(item)

    
    def guardar_desde_kris(self, kris: Kris, indice: int) -> Item:
        """Mueve un ítem del bolsillo de Kris al baúl de forma atómica."""
        if not (0 <= indice < len(kris.inventario)):
            raise IndiceInvalidoError(
                f"El slot {indice} no existe en el inventario de Kris."
            )
        if len(self._items_guardados) >= self._capacidad_max:
            raise BaulLlenoError(
                f"El baúl está lleno (máximo {self._capacidad_max} ítems)."
            )
        item = kris.tirar_item(indice)
        self._items_guardados.append(item)
        return item

    def retirar_hacia_kris(self, kris: Kris, indice: int) -> Item:
        """Mueve un ítem del baúl al bolsillo de Kris de forma atómica."""
        if not (0 <= indice < len(self._items_guardados)):
            raise IndiceInvalidoError(f"El slot {indice} no existe en el baúl.")
        if len(kris.inventario) >= kris.CAPACIDAD_INVENTARIO:
            raise InventarioLlenoError(
                "El inventario de Kris está lleno; no puedes retirar más ítems."
            )
        item = self._items_guardados.pop(indice)
        kris.agregar_item(item)
        return item

    def tirar_item(self, indice: int) -> Item:
        """Elimina definitivamente un ítem del baúl y lo devuelve."""
        if not (0 <= indice < len(self._items_guardados)):
            raise IndiceInvalidoError(f"El slot {indice} no existe en el baúl.")
        return self._items_guardados.pop(indice)
    
    def diccionario(self) -> dict:
        return {
            "capacidad_max": self._capacidad_max,
            "items_guardados": [item.diccionario() for item in self._items_guardados],
        }

    def restaurar_estado(self, data: dict) -> None:
        if not isinstance(data, dict):
            raise PersistenciaError("Los datos del baúl deben ser un diccionario.")
        raw_items = data.get("items_guardados", [])
        if not isinstance(raw_items, list):
            raise PersistenciaError("Los ítems del baúl guardado deben ser una lista.")
        items_nuevos = [Item.desde_diccionario(raw) for raw in raw_items]
        if len(items_nuevos) > self._capacidad_max:
            raise PersistenciaError(
                f"El baúl guardado excede la capacidad de {self._capacidad_max} ítems."
            )
        self._items_guardados = items_nuevos


class IRepositorioEstado(ABC):
    @abstractmethod
    def guardar_checkpoint(self, habitacion: Habitacion) -> None:
        """Persiste el estado actual de la habitación (Kris y Baúl)."""

    @abstractmethod
    def cargar_checkpoint(self) -> dict:
        """Lee y retorna el diccionario del último checkpoint guardado."""

    @abstractmethod
    def guardar_catalogo(self, catalogo: CatalogoDEBUG) -> None:
        """Persiste inmediatamente las recetas del catálogo de debug."""

    @abstractmethod
    def cargar_catalogo(self) -> list[Item]:
        """Lee y reconstruye las plantillas de ítems del catálogo de debug."""


class CatalogoDEBUG:
    def __init__(self, repositorio: Optional[IRepositorioEstado] = None) -> None:
        self._recetas: dict[str, Item] = {}
        self._repositorio: Optional[IRepositorioEstado] = repositorio

    @staticmethod
    def _normalizar(nombre: str) -> str:
        return nombre.strip().lower()

    def registrar_receta(self, plantilla: Item, persistir: bool = True) -> None:
        clave = self._normalizar(plantilla.nombre)
        if clave in self._recetas:
            raise ItemDuplicadoError(
                f"Ya existe una receta registrada con el nombre '{plantilla.nombre}'."
            )
        self._recetas[clave] = copy.deepcopy(plantilla)
        if persistir and self._repositorio is not None:
            self._repositorio.guardar_catalogo(self)

    def eliminar_receta(self, nombre: str, persistir: bool = True) -> None:
        self._obtener_plantilla(nombre)  # KeyError si no existe
        copia = dict(self._recetas)
        del self._recetas[self._normalizar(nombre)]
        if persistir:
            self._guardar_o_deshacer(copia)

    def actualizar_receta(self, nombre_anterior: str, plantilla: Item, persistir: bool = True) -> None:
        self._obtener_plantilla(nombre_anterior)
        anterior = self._normalizar(nombre_anterior)
        nueva = self._normalizar(plantilla.nombre)
        if nueva != anterior and nueva in self._recetas:
            raise ItemDuplicadoError(f"Ya existe una receta llamada '{plantilla.nombre}'.")
        copia = dict(self._recetas)
        self._recetas = {
            (nueva if clave == anterior else clave): (copy.deepcopy(plantilla) if clave == anterior else item)
            for clave, item in copia.items()
        }
        if persistir:
            self._guardar_o_deshacer(copia)

    def _guardar_o_deshacer(self, copia: dict) -> None:
        if self._repositorio is None:
            return
        try:
            self._repositorio.guardar_catalogo(self)
        except Exception:
            self._recetas = copia
            raise
        
    def _obtener_plantilla(self, nombre: str) -> Item:
        clave = self._normalizar(nombre)
        if clave not in self._recetas:
            raise KeyError(f"La receta '{nombre}' no existe en el catálogo.")
        return self._recetas[clave]

    def instanciar_a_inventario(self, nombre: str, kris: Kris) -> Item:
        plantilla = self._obtener_plantilla(nombre)
        nueva_instancia = copy.deepcopy(plantilla)
        kris.agregar_item(nueva_instancia)
        return nueva_instancia

    def instanciar_a_baul(self, nombre: str, baul: Baul) -> Item:
        plantilla = self._obtener_plantilla(nombre)
        nueva_instancia = copy.deepcopy(plantilla)
        baul.agregar_item(nueva_instancia)
        return nueva_instancia

    def listar_recetas(self) -> list[Item]:
        return [copy.deepcopy(item) for item in self._recetas.values()]

    def diccionario(self) -> dict:
        return {
            "recetas": [item.diccionario() for item in self._recetas.values()]
        }


class Habitacion:
    def __init__(
        self,
        nombre_sala: str,
        spawn_x: int = 100,
        spawn_y: int = 100,
        repositorio: Optional[IRepositorioEstado] = None,
    ) -> None:
        self._nombre_sala: str = nombre_sala
        self._spawn_x: int = spawn_x
        self._spawn_y: int = spawn_y
        self._repositorio: Optional[IRepositorioEstado] = repositorio
        self._kris: Kris = Kris(pos_x=spawn_x, pos_y=spawn_y)
        self._baul: Baul = Baul()
        self._catalogo: CatalogoDEBUG = CatalogoDEBUG(repositorio=repositorio)

    @property
    def nombre_sala(self) -> str:
        return self._nombre_sala

    @property
    def spawn_x(self) -> int:
        return self._spawn_x

    @property
    def spawn_y(self) -> int:
        return self._spawn_y

    @property
    def kris(self) -> Kris:
        return self._kris

    @property
    def baul(self) -> Baul:
        return self._baul

    @property
    def catalogo(self) -> CatalogoDEBUG:
        return self._catalogo

    def activar_checkpoint(self, x: int, y: int) -> None:
        """Actualiza el punto de reaparición y guarda el estado en persistencia."""
        self._spawn_x = x
        self._spawn_y = y
        self._kris.mover_a(x, y)
        if self._repositorio is not None:
            self._repositorio.guardar_checkpoint(self)

    
    def restaurar_desde_checkpoint(self) -> None:
        """Restaura in-place a Kris y Baul al último checkpoint sin borrar el catálogo."""
        if self._repositorio is None:
            raise RuntimeError("No hay un repositorio configurado para restaurar la partida.")
        datos = self._repositorio.cargar_checkpoint()
        if not isinstance(datos, dict):
            raise PersistenciaError("El checkpoint debe ser un objeto JSON válido.")
        try:
            self._spawn_x = int(datos.get("spawn_x", self._spawn_x))
            self._spawn_y = int(datos.get("spawn_y", self._spawn_y))
            self._kris.restaurar_estado(datos["kris"])
            self._baul.restaurar_estado(datos["baul"])
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise PersistenciaError(f"Datos corruptos en el checkpoint: {exc}") from exc

    def diccionario(self) -> dict:
        return {
            "nombre_sala": self._nombre_sala,
            "spawn_x": self._spawn_x,
            "spawn_y": self._spawn_y,
            "kris": self._kris.diccionario(),
            "baul": self._baul.diccionario(),
        }        