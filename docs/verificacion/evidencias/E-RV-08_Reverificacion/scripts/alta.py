from h import *
def alta_propiedad(pg, nombre, tipo='Casa', estado='Activa', modalidad='Tradicional', ident='778800'):
    pg.goto(BASE+'/propiedades/nueva/')
    pg.fill('#id_nombre_propiedad',nombre); pg.select_option('#id_tipo_inmueble',label=tipo); pg.select_option('#id_estado',label=estado)
    pg.select_option('#id_provincia',label='Pichincha'); pg.wait_for_timeout(400)
    pg.select_option('#id_ciudad',label='Rumiñahui'); pg.wait_for_timeout(400)
    pg.select_option('#id_parroquia',index=1)
    pg.fill('#id_calle_principal','Av. Los Shyris'); pg.fill('#id_calle_secundaria','Calle Portugal')
    pg.check('#id_tipo_identificador_0'); pg.fill('#id_identificador',ident)
    pg.select_option('#id_modalidad',label=modalidad); pg.fill('#id_modalidad_desde','2026-12-01')
    pg.click('main form button.btn-primary'); pg.wait_for_load_state('networkidle')
    return int(pg.url.rstrip('/').split('/')[-1])
