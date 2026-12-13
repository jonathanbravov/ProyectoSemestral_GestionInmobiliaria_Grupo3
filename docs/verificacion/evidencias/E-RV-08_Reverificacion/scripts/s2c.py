from h import *
import json
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
pid=12
pg.goto(BASE+f'/movimientos/registrar/?desde_propiedad={pid}&tipo=EGRESO'); pg.wait_for_load_state('networkidle')
R['tipo_visible']=pg.query_selector('#id_tipo') is not None
R['cats']=pg.eval_on_selector_all('#id_categoria option','os=>os.map(o=>o.textContent.trim())')
shot(pg,'12_inactiva_solo_gasto_form')
# forged POST: tipo=INGRESO + ingreso category
tok=pg.eval_on_selector('input[name=csrfmiddlewaretoken]','e=>e.value')
import subprocess
cat_ing=subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','swgi','-tAc',"select id_categoria from categorias where entidad_categoria='INGRESO' limit 1"],capture_output=True,text=True).stdout.strip()
R['cat_ing']=cat_ing
r=ctx.request.post(BASE+f'/movimientos/registrar/?desde_propiedad={pid}&tipo=INGRESO',form={'csrfmiddlewaretoken':tok,'tipo':'INGRESO','propiedad':str(pid),'categoria':cat_ing,'fecha_efectiva':'2026-12-10','monto':'100','descripcion':'Ingreso forzado','tipo_documento':'OTRO','numero_documento':''},headers={'Referer':BASE+'/movimientos/registrar/'})
txt=r.text()
import re as _re
R['forzado_status']=r.status
R['forzado_errores']=_re.findall(r'class="[^"]*(?:errorlist|alert)[^"]*"[^>]*>(.*?)</',txt,_re.S)[:5]
for u in ['/movimientos/pagos/nuevo/','/movimientos/devoluciones/nueva/']:
    pg.goto(BASE+u+f'?desde_propiedad={pid}'); pg.wait_for_load_state('networkidle')
    R[u]=[pg.url, pg.inner_text('body')[:0]]
    al=pg.query_selector_all('.alert, .aviso, [role=alert]')
    R[u].append([a.inner_text() for a in al])
    shot(pg,'13_inactiva_'+u.strip('/').replace('/','_'))
# gasto real
pg.goto(BASE+f'/movimientos/registrar/?desde_propiedad={pid}&tipo=EGRESO'); pg.wait_for_load_state('networkidle')
opts=pg.eval_on_selector_all('#id_categoria option','os=>os.map(o=>[o.value,o.textContent.trim()])')
val=[v for v,t in opts if v][0]; R['cat_gasto']=[t for v,t in opts if v==val]
pg.select_option('#id_categoria',val); pg.fill('#id_fecha_efectiva','2026-12-10'); pg.fill('#id_monto','25.40'); pg.fill('#id_descripcion','Agua potable verificación CR-13')
pg.select_option('#id_tipo_documento',index=0)
td=pg.eval_on_selector('#id_tipo_documento','e=>e.value'); R['td']=td
if pg.eval_on_selector('#id_numero_documento','e=>e.required'): pg.fill('#id_numero_documento','001-001-000123')
pg.click('form.swgi-form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle')
R['gasto_url']=pg.url; R['gasto_msgs']=[a.inner_text() for a in pg.query_selector_all('.alert, .aviso, [role=alert], .errorlist')]
shot(pg,'14_inactiva_gasto_registrado')
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r2c.json','w'),ensure_ascii=False,indent=1)
b.close(); p.stop()
