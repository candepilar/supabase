# -*- coding: utf-8 -*-
"""Doble en memoria del cliente de supabase-py: implementa el subconjunto de
la API fluida (.table().select().eq().in_().order().limit().execute(), más
insert/update/delete/upsert) que usan matching.py y main.py, para poder
testear esa lógica sin pegarle a la base real."""


class FakeResult:
    def __init__(self, data):
        self.data = data
        self.count = len(data)


class FakeQuery:
    def __init__(self, tabla, op, payload=None, on_conflict=None):
        self.tabla = tabla
        self.op = op
        self.payload = payload
        self.on_conflict = on_conflict
        self.filtros = []
        self.limite = None
        self.orden_col = None
        self.orden_desc = False

    def select(self, *_args, **_kwargs):
        return self

    def eq(self, col, val):
        self.filtros.append(('eq', col, val))
        return self

    def in_(self, col, vals):
        self.filtros.append(('in', col, list(vals)))
        return self

    def limit(self, n):
        self.limite = n
        return self

    def order(self, col, desc=False):
        self.orden_col = col
        self.orden_desc = desc
        return self

    def _coincide(self, fila):
        for kind, col, val in self.filtros:
            valor_fila = fila.get(col)
            if kind == 'eq':
                if valor_fila != val and str(valor_fila) != str(val):
                    return False
            elif kind == 'in':
                if valor_fila not in val and str(valor_fila) not in {str(v) for v in val}:
                    return False
        return True

    def execute(self):
        filas = self.tabla.store.setdefault(self.tabla.nombre, [])

        if self.op == 'select':
            resultado = [dict(f) for f in filas if self._coincide(f)]
            if self.orden_col:
                resultado.sort(key=lambda f: f.get(self.orden_col), reverse=self.orden_desc)
            if self.limite is not None:
                resultado = resultado[:self.limite]
            return FakeResult(resultado)

        if self.op == 'insert':
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            insertadas = []
            for item in items:
                nueva = dict(item)
                if 'id' not in nueva:
                    existentes = [f['id'] for f in filas if isinstance(f.get('id'), int)]
                    nueva['id'] = (max(existentes) + 1) if existentes else 1
                filas.append(nueva)
                insertadas.append(dict(nueva))
            return FakeResult(insertadas)

        if self.op == 'update':
            actualizadas = []
            for f in filas:
                if self._coincide(f):
                    f.update(self.payload)
                    actualizadas.append(dict(f))
            return FakeResult(actualizadas)

        if self.op == 'delete':
            borradas = [f for f in filas if self._coincide(f)]
            self.tabla.store[self.tabla.nombre] = [f for f in filas if not self._coincide(f)]
            return FakeResult(borradas)

        if self.op == 'upsert':
            # Postgrest real: en conflicto, actualiza pisando con NULL
            # cualquier columna que la fila ya tuviera pero que este
            # upsert puntual no incluya en su JSON — no es un merge de
            # dict de Python (que solo toca claves presentes). Este fue
            # justo el bug real que rompió producción (ver
            # matching.py::_obtener_embeddings), por eso el fake lo
            # replica en vez de hacer un merge "seguro".
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            resultado = []
            for item in items:
                existente = None
                if self.on_conflict:
                    existente = next((f for f in filas if f.get(self.on_conflict) == item.get(self.on_conflict)), None)
                if existente is not None:
                    columnas = set(existente.keys()) | set(item.keys())
                    for col in columnas:
                        existente[col] = item.get(col)
                    resultado.append(dict(existente))
                else:
                    nueva = dict(item)
                    filas.append(nueva)
                    resultado.append(dict(nueva))
            return FakeResult(resultado)

        raise ValueError(f"operación no soportada por el fake: {self.op}")


class FakeTable:
    def __init__(self, store, nombre):
        self.store = store
        self.nombre = nombre

    def select(self, *_args, **_kwargs):
        return FakeQuery(self, 'select')

    def insert(self, payload):
        return FakeQuery(self, 'insert', payload)

    def update(self, payload):
        return FakeQuery(self, 'update', payload)

    def delete(self):
        return FakeQuery(self, 'delete')

    def upsert(self, payload, on_conflict=None):
        return FakeQuery(self, 'upsert', payload, on_conflict=on_conflict)


class FakeSupabase:
    """seed: dict {nombre_tabla: [filas...]} con el estado inicial."""
    def __init__(self, seed=None):
        self.store = {tabla: [dict(f) for f in filas] for tabla, filas in (seed or {}).items()}

    def table(self, nombre):
        return FakeTable(self.store, nombre)
