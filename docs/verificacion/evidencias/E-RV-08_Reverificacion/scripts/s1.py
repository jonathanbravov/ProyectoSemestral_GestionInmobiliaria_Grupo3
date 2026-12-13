import sys, json; sys.path.insert(0,'/home/user/ev')
from h import *
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test'); R={}
pg.goto(BASE+'/propiedades/nueva/')
pg.fill('#id_nombre_propiedad','Casa Valle verificación 11')
pg.select_option('#id_tipo_inmueble',label='Casa'); pg.select_option('#id_estado',label='Activa')
pg.select_option('#id_provincia',label='Pichincha'); pg.wait_for_timeout(500)
opts=pg.eval_on_selector('#id_ciudad','e=>[...e.options].map(o=>o.text)'); print('ciudades',opts[:5])
pg.select_option('#id_ciudad',label='Rumiñahui' if 'Rumiñahui' in opts else opts[1]); pg.wait_for_timeout(500)
po=pg.eval_on_selector('#id_parroquia','e=>[...e.options].map(o=>o.text)'); print('parroquias',po[:4])
if len(po)>1: pg.select_option('#id_parroquia',label=po[1])
pg.fill('#id_calle_principal','Av. General Rumiñahui'); pg.fill('#id_calle_secundaria','Calle Montúfar')
pg.check('#id_tipo_identificador_0'); pg.fill('#id_identificador','778899')
pg.select_option('#id_modalidad',label='Tradicional'); pg.fill('#id_modalidad_desde','2026-12-01')
shot(pg,'01_propiedad_11_formulario')
pg.click('form.swgi-form button.btn-primary, form button.btn-primary'); pg.wait_for_load_state('networkidle')
print('url',pg.url); shot(pg,'02_propiedad_11_ficha')
R['alta_url']=pg.url
pg.goto(BASE+'/propiedades/'); n=len(pg.query_selector_all('main table tbody tr')); R['total_listado']=n; shot(pg,'03_listado_11_propiedades')
pg.select_option('select[name=modalidad]',label='Temporal'); pg.wait_for_timeout(300)
if pg.query_selector('main form button'): pg.click('main form button'); 
pg.wait_for_load_state('networkidle'); R['filtro_temporal']=[t.inner_text()[:40] for t in pg.query_selector_all('main table tbody tr td:first-child')]
shot(pg,'04_filtro_temporal')
pg.goto(BASE+'/propiedades/'); pg.select_option('select[name=tipo]',label='Casa'); 
if pg.query_selector('main form button'): pg.click('main form button')
pg.wait_for_load_state('networkidle'); R['filtro_casa']=[t.inner_text()[:40] for t in pg.query_selector_all('main table tbody tr td:first-child')]
shot(pg,'05_filtro_casa')
print(json.dumps(R,ensure_ascii=False,indent=0))
b.close(); p.stop()
