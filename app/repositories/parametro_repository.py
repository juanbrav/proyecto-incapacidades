"""Acceso a los parámetros del procedimiento: entidades, plazos, requisitos y reglas."""
from app.extensions import db
from app.models import (Entidad, PlazoTranscripcion, ReglaReconocimiento, RequisitoDocumental)
from app.repositories.base_repository import BaseRepository


class ParametroRepository(BaseRepository):
    modelo = Entidad

    def entidades(self, tipo=None, soloActivas=False):
        consulta = db.select(Entidad).order_by(Entidad.tipo.desc(), Entidad.nombre)
        if tipo:
            consulta = consulta.where(Entidad.tipo == tipo)
        if soloActivas:
            consulta = consulta.where(Entidad.activa.is_(True))
        return db.session.scalars(consulta).all()

    def obtenerPlazo(self, entidad, tipoEvento):
        return entidad.obtenerPlazo(tipoEvento)

    def obtenerRequisitos(self, tipoEvento):
        consulta = (db.select(RequisitoDocumental)
                    .where(RequisitoDocumental.tipoEvento == tipoEvento)
                    .order_by(RequisitoDocumental.id))
        return db.session.scalars(consulta).all()

    def todosLosRequisitos(self):
        consulta = db.select(RequisitoDocumental).order_by(
            RequisitoDocumental.tipoEvento, RequisitoDocumental.id)
        return db.session.scalars(consulta).all()

    def obtenerReglas(self, clase):
        consulta = (db.select(ReglaReconocimiento)
                    .where(ReglaReconocimiento.tipoIncapacidad == clase)
                    .order_by(ReglaReconocimiento.diaDesde))
        return db.session.scalars(consulta).all()

    def todasLasReglas(self):
        consulta = db.select(ReglaReconocimiento).order_by(
            ReglaReconocimiento.tipoIncapacidad, ReglaReconocimiento.diaDesde)
        return db.session.scalars(consulta).all()

    def buscarPlazo(self, id_):
        return db.session.get(PlazoTranscripcion, id_)

    def buscarRequisito(self, id_):
        return db.session.get(RequisitoDocumental, id_)

    def buscarRegla(self, id_):
        return db.session.get(ReglaReconocimiento, id_)
