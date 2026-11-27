"""Repositorio base: operaciones comunes de acceso a datos (interfaz IRepositorio de CMP-01)."""
from app.extensions import db


class BaseRepository:
    modelo = None

    def buscar(self, id_):
        return db.session.get(self.modelo, id_)

    def buscarObligatorio(self, id_):
        obj = self.buscar(id_)
        if obj is None:
            from werkzeug.exceptions import NotFound
            raise NotFound()
        return obj

    def listar(self):
        return db.session.scalars(db.select(self.modelo)).all()

    def guardar(self, obj):
        db.session.add(obj)
        return obj

    def eliminar(self, obj):
        db.session.delete(obj)

    def confirmar(self):
        db.session.commit()

    def deshacer(self):
        db.session.rollback()
