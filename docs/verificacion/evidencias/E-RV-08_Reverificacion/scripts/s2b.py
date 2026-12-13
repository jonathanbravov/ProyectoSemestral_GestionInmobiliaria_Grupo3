import sys, json; sys.path.insert(0,'/home/user/ev')
from h import *; from alta import alta_propiedad
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test'); R={}
def avisos(): return [e.inner_text().strip()[:200] for e in pg.query_selector_all('.swgi-aviso-texto, .invalid-feedback.d-block, main .alert') if e.inner_text().strip()]
pid=alta_propiedad(pg,'Departamento inactivo verificación',tipo='Departamento',estado='Inactiva',ident='554433'); R['pid']=pid
shot(pg,'09_propiedad_inactiva_ficha'); R['ficha']=avisos()
R['botones_ficha']=[a.inner_text().strip() for a in pg.query_selector_all('main a.btn, main button')][:15]
for nombre,url in [('contrato',f'/contratos/nuevo/arrendamiento/?propiedad={pid}'),('inventario',f'/inventario/propiedad/{pid}/item/nuevo/'),('modalidad',f'/propiedades/{pid}/modalidad/'),('ingreso',f'/movimientos/registrar/?propiedad={pid}&tipo=INGRESO')]:
    pg.goto(BASE+url); pg.wait_for_load_state('networkidle')
    R['bloqueo_'+nombre]={'url':pg.url.replace(BASE,''),'avisos':avisos()}
    if nombre=='contrato': R['contrato_props']=pg.eval_on_selector('#id_propiedad','e=>[...e.options].map(o=>o.text)') if pg.query_selector('#id_propiedad') else None
    shot(pg,f'10_inactiva_{nombre}')
pg.goto(BASE+f'/movimientos/registrar/?propiedad={pid}'); pg.wait_for_load_state('networkidle')
R['gasto']={'url':pg.url.replace(BASE,''),'avisos':avisos(),'tipos':pg.eval_on_selector('#id_tipo','e=>[...e.options].map(o=>o.text)') if pg.query_selector('#id_tipo') else None}
shot(pg,'11_inactiva_form_gasto')
json.dump(R,open('r2b.json','w'),ensure_ascii=False,indent=1); print(json.dumps(R,ensure_ascii=False,indent=1))
b.close(); p.stop()
