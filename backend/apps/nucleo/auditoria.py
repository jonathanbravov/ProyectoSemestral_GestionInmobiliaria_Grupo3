"""Registro de auditoría (RNF-13): quién hizo qué y cuándo."""
from .models import AccionAuditoria, Auditoria


def auditar(usuario, descripcion, accion, *, tabla=None, registro_id=None):
    """Crea una fila en auditorias y su acción asociada. `accion` es un texto corto (CREAR, ANULAR, ...)."""
    registro = Auditoria.objects.create(usuario=usuario, descripcion_auditoria=descripcion[:2000],
                                        tabla_afectada=tabla, id_registro=registro_id)
    AccionAuditoria.objects.create(auditoria=registro, accion=accion[:50])
    return registro
