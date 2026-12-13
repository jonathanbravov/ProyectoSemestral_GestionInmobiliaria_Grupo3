from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}; pid=12
p,b=nav()
def boton(pg): return pg.query_selector(f'form[action$="/propiedades/{pid}/activar/"]') is not None
# contador
ctx,pg=login(b,'contador@swgi.test'); pg.goto(BASE+f'/propiedades/{pid}/'); pg.wait_for_load_state('networkidle')
R['contador_ficha_url']=pg.url; R['contador_boton']=boton(pg); shot(pg,'16_contador_ficha_inactiva')
tok=pg.eval_on_selector('input[name=csrfmiddlewaretoken]','e=>e.value') if pg.query_selector('input[name=csrfmiddlewaretoken]') else ''
r=ctx.request.post(BASE+f'/propiedades/{pid}/activar/',form={'csrfmiddlewaretoken':tok},headers={'Referer':BASE+f'/propiedades/{pid}/'},max_redirects=0)
R['contador_post_status']=r.status; R['contador_post_loc']=r.headers.get('location')
R['estado_tras_contador']=q(f"select e.nombre_estado from propiedades p join estados e using(id_estado) where id_propiedad={pid}")
ctx.close()
# admin
ctx,pg=login(b,'admin@swgi.test'); pg.goto(BASE+f'/propiedades/{pid}/'); pg.wait_for_load_state('networkidle')
R['admin_ficha_url']=pg.url; R['admin_boton']=boton(pg); shot(pg,'17_admin_ficha_inactiva'); ctx.close()
# propietario activa
ctx,pg=login(b,'propietario@swgi.test'); pg.goto(BASE+f'/propiedades/{pid}/'); pg.wait_for_load_state('networkidle')
R['prop_boton']=boton(pg)
pg.click(f'form[action$="/propiedades/{pid}/activar/"] button'); pg.wait_for_load_state('networkidle')
R['prop_msgs']=[a.inner_text() for a in pg.query_selector_all('.alert, [role=alert]')]
shot(pg,'18_propietario_activa')
R['estado_final']=q(f"select e.nombre_estado from propiedades p join estados e using(id_estado) where id_propiedad={pid}")
pg.goto(BASE+f'/movimientos/nuevo/?desde_propiedad={pid}'); pg.wait_for_load_state('networkidle')
R['opciones_tras_activar']=[a.inner_text().strip() for a in pg.query_selector_all('main a') if 'registrar' in (a.get_attribute('href') or '') or 'pagos' in (a.get_attribute('href') or '') or 'devoluc' in (a.get_attribute('href') or '')]
shot(pg,'19_activa_opciones_movimiento')
R['auditoria']=q(f"select a.descripcion_auditoria from auditorias a where a.descripcion_auditoria ilike 'Propiedad {pid}:%' order by 1")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r2e.json','w'),ensure_ascii=False,indent=1)
b.close(); p.stop()
