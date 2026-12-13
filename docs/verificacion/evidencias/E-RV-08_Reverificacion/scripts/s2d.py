from h import *
import json,subprocess,re
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
pid=12
R['movs_antes']=q(f"select count(*) from movimientos_financieros where id_propiedad={pid}")
cat=q("select id_categoria from categorias where entidad_categoria='INGRESO' and nombre_categoria not ilike '%canon%' limit 1")
pg.goto(BASE+f'/movimientos/registrar/?desde_propiedad={pid}'); pg.wait_for_load_state('networkidle')
tok=pg.eval_on_selector('input[name=csrfmiddlewaretoken]','e=>e.value')
r=ctx.request.post(BASE+f'/movimientos/registrar/?desde_propiedad={pid}',multipart={'csrfmiddlewaretoken':tok,'tipo':'INGRESO','propiedad':str(pid),'categoria':cat,'fecha_efectiva':'2026-12-10','monto':'100','descripcion':'Ingreso forzado','tipo_documento':'OTRO','numero_documento':''},headers={'Referer':BASE+'/movimientos/registrar/'})
t=r.text()
t2=re.sub(r'<[^>]+>',' ',t); t2=re.sub(r'\s+',' ',t2)
R['status']=r.status
R['errores']=[m for m in ['La categoría no corresponde','solo admite gastos','Seleccione una opción válida','inactiva'] if m in t2]
i=t2.find('Seleccione'); R['frag']=t2[i-80:i+120] if i>0 else ''
R['movs_despues']=q(f"select count(*) from movimientos_financieros where id_propiedad={pid}")
R['movs_detalle']=q(f"select m.id_movimiento, m.tipo_movimiento, c.entidad_categoria, c.nombre_categoria, m.monto from movimientos_financieros m join categorias c using(id_categoria) where id_propiedad={pid}")
open('/home/user/ev/capturas/15_inactiva_ingreso_forzado.html','w').write(t)
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r2d.json','w'),ensure_ascii=False,indent=1)
b.close(); p.stop()
