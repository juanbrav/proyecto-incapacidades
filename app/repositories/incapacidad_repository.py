"""Acceso a datos de incapacidades, colaboradores, pagos y gestiones de cobro."""
from datetime import date

from sqlalchemy import func, or_

from app.extensions import db
from app.models import (Alerta, Colaborador, Conciliacion, EstadoIncapacidad, GestionCobro,
                        Incapacidad, Pago, Usuario)
from app.repositories.base_repository import BaseRepository


class IncapacidadRepository(BaseRepository):
    modelo = Incapacidad

    # ----- Incapacidades -----

    def listarFiltrado(self, estado=None, entidad_id=None, colaborador_id=None, periodo=None,
                       texto=None, estados=None):
        consulta = db.select(Incapacidad).join(Colaborador)
        if estado:
            consulta = consulta.where(Incapacidad.estado == EstadoIncapacidad(estado))
        if estados:
            consulta = consulta.where(Incapacidad.estado.in_(estados))
        if entidad_id:
            consulta = consulta.where(Incapacidad.entidad_id == entidad_id)
        if colaborador_id:
            consulta = consulta.where(Incapacidad.colaborador_id == colaborador_id)
        if periodo:  # AAAA-MM: incapacidades que tocan ese mes
            anio, mes = (int(x) for x in periodo.split("-"))
            inicioMes = date(anio, mes, 1)
            finMes = date(anio + (mes == 12), mes % 12 + 1, 1)
            consulta = consulta.where(Incapacidad.fechaInicio < finMes,
                                      Incapacidad.fechaFin >= inicioMes)
        if texto:
            patron = f"%{texto.strip()}%"
            consulta = consulta.where(or_(Incapacidad.consecutivo.ilike(patron),
                                          Colaborador.nombres.ilike(patron),
                                          Colaborador.documento.ilike(patron)))
        return db.session.scalars(consulta.order_by(Incapacidad.fechaRegistro.desc())).all()

    def porEstado(self, *estados):
        consulta = (db.select(Incapacidad).where(Incapacidad.estado.in_(estados))
                    .order_by(Incapacidad.fechaInicio))
        return db.session.scalars(consulta).all()

    def conteoPorEstado(self):
        filas = db.session.execute(
            db.select(Incapacidad.estado, func.count()).group_by(Incapacidad.estado)).all()
        return {estado: total for estado, total in filas}

    def siguienteConsecutivo(self, anio):
        prefijo = f"INC-{anio}-"
        ultimo = db.session.scalar(
            db.select(func.max(Incapacidad.consecutivo)).where(Incapacidad.consecutivo.like(prefijo + "%")))
        numero = int(ultimo.rsplit("-", 1)[1]) + 1 if ultimo else 1
        return f"{prefijo}{numero:04d}"

    def anterioresDelColaborador(self, colaborador_id, excluir_id=None):
        consulta = (db.select(Incapacidad).where(Incapacidad.colaborador_id == colaborador_id)
                    .order_by(Incapacidad.fechaInicio.desc()))
        if excluir_id:
            consulta = consulta.where(Incapacidad.id != excluir_id)
        return db.session.scalars(consulta).all()

    # ----- Colaboradores y usuarios -----

    def colaboradores(self):
        return db.session.scalars(db.select(Colaborador).order_by(Colaborador.nombres)).all()

    def buscarColaborador(self, id_):
        return db.session.get(Colaborador, id_)

    def colaboradorPorDocumento(self, documento):
        return db.session.scalar(db.select(Colaborador).where(Colaborador.documento == documento))

    def usuarios(self):
        return db.session.scalars(db.select(Usuario).order_by(Usuario.nombreUsuario)).all()

    def usuarioPorNombre(self, nombre):
        return db.session.scalar(db.select(Usuario).where(Usuario.nombreUsuario == nombre))

    def buscarUsuario(self, id_):
        return db.session.get(Usuario, id_)

    # ----- Pagos, cobro, conciliación y alertas -----

    def pagoPorReferencia(self, referencia):
        return db.session.scalar(db.select(Pago).where(Pago.referencia == referencia))

    def pagosDelPeriodo(self, periodo):
        anio, mes = (int(x) for x in periodo.split("-"))
        inicio = date(anio, mes, 1)
        fin = date(anio + (mes == 12), mes % 12 + 1, 1)
        consulta = (db.select(Pago).where(Pago.fecha >= inicio, Pago.fecha < fin)
                    .order_by(Pago.fecha))
        return db.session.scalars(consulta).all()

    def pagos(self):
        return db.session.scalars(db.select(Pago).order_by(Pago.fecha.desc())).all()

    def gestionesCobro(self, abiertas=None):
        consulta = db.select(GestionCobro).order_by(GestionCobro.fechaInicio.desc())
        gestiones = db.session.scalars(consulta).all()
        if abiertas is None:
            return gestiones
        return [g for g in gestiones if g.abierta == abiertas]

    def buscarGestion(self, id_):
        return db.session.get(GestionCobro, id_)

    def conciliaciones(self):
        return db.session.scalars(db.select(Conciliacion).order_by(Conciliacion.id.desc())).all()

    def buscarConciliacion(self, id_):
        return db.session.get(Conciliacion, id_)

    def alertas(self, soloPendientes=True, roles=None):
        consulta = db.select(Alerta).order_by(Alerta.atendida, Alerta.fecha.desc(), Alerta.id.desc())
        if soloPendientes:
            consulta = consulta.where(Alerta.atendida.is_(False))
        if roles:
            consulta = consulta.where(Alerta.destinatarioRol.in_(roles))
        return db.session.scalars(consulta).all()

    def buscarAlerta(self, id_):
        return db.session.get(Alerta, id_)

    def alertaPendiente(self, tipo, incapacidad_id):
        return db.session.scalar(db.select(Alerta).where(
            Alerta.tipo == tipo, Alerta.incapacidad_id == incapacidad_id, Alerta.atendida.is_(False)))
