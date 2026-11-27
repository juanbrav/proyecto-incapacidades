"""Servicios: lógica de negocio con las reglas del procedimiento de incapacidades."""


class ErrorNegocio(Exception):
    """Una regla del procedimiento impide la operación. El mensaje se muestra al usuario."""
