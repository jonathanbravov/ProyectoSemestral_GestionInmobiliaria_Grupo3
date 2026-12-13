import sys, json; sys.path.insert(0,'/home/user/ev')
from h import *
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test'); R={}
def avisos(): return [e.inner_text().strip()[:200] for e in pg.query_selector_all('.swgi-aviso-texto, .invalid-feedback.d-block, .alert')]
# --- cambio de modalidad programado (RF-05/06)
pg.goto(BASE+'/propiedades/11/modalidad/'); pg.select_option('#id_modalidad',label='Temporal')
pg.check('input[name=accion][value=programar]'); shot(pg,'06_modalidad_programar_form')
pg.click('form.swgi-form button.btn-primary, main form button.btn-primary'); pg.wait_for_load_state('networkidle')
R['programar']=avisos(); shot(pg,'07_modalidad_programada_ficha')
R['ficha_texto']=[l for l in pg.inner_text('main').split('\n') if 'Vigente' in l or 'rogramad' in l or '2027' in l][:6]
pg.goto(BASE+'/propiedades/11/modalidad/'); 
try:
    pg.select_option('#id_modalidad',index=1); pg.check('input[name=accion][value=programar]')
    pg.click('main form button.btn-primary'); pg.wait_for_load_state('networkidle')
except Exception as e: R['segundo_err']=str(e)[:100]
R['segundo_cambio']=avisos(); shot(pg,'08_modalidad_segundo_cambio_rechazado')
# --- propiedad inactiva (CR-13) sobre Propiedad de prueba 4 (id 4, tradicional)
pg.goto(BASE+'/propiedades/4/editar/'); pg.select_option('#id_estado',label='Inactiva')
pg.click('main form button.btn-primary'); pg.wait_for_load_state('networkidle'); R['inactivar']=avisos(); shot(pg,'09_propiedad_inactiva_ficha')
for nombre,url in [('contrato','/contratos/nuevo/arrendamiento/?propiedad=4'),('inventario','/inventario/propiedad/4/item/nuevo/'),('modalidad','/propiedades/4/modalidad/'),('ingreso','/movimientos/registrar/?propiedad=4&tipo=INGRESO')]:
    pg.goto(BASE+url); pg.wait_for_load_state('networkidle')
    R['bloqueo_'+nombre]={'url':pg.url,'avisos':avisos()}
    shot(pg,f'10_inactiva_{nombre}')
# gasto permitido
pg.goto(BASE+'/movimientos/registrar/?propiedad=4')
R['gasto_form_tipos']=pg.eval_on_selector('#id_tipo','e=>[...e.options].map(o=>o.text)')
R['gasto_form_props']=pg.eval_on_selector('#id_propiedad','e=>[...e.options].filter(o=>o.selected).map(o=>o.text)')
shot(pg,'11_inactiva_form_gasto')
print(json.dumps(R,ensure_ascii=False,indent=1))
b.close(); p.stop()
