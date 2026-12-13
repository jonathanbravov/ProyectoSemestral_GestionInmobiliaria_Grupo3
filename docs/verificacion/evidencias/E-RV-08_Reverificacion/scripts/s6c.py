from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
def msgs(): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
pg.goto(BASE+'/inventario/item/7/estado/'); pg.wait_for_load_state('networkidle')
pg.select_option('[name=estado]','8'); pg.wait_for_timeout(300); pg.fill('[name=cantidad_baja]','1'); pg.fill('[name=observaciones]','Pantalla rota (verificación RF-33)')
pg.click('form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['baja']=[pg.url,msgs()]; shot(pg,'44_baja_temporal')
baja=q("select id_item from items_inventario i join estados e using(id_estado) where id_propiedad=5 and e.nombre_estado='Dado de baja' order by 1 desc limit 1"); R['item_baja']=baja
pg.goto(BASE+f'/inventario/item/{baja}/'); pg.wait_for_load_state('networkidle'); shot(pg,'45_item_baja_sin_reponer')
R['btns_item_baja']=[x.inner_text().strip() for x in pg.query_selector_all('main a, main button')]
pg.goto(BASE+f'/inventario/item/{baja}/reponer/'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['reponer_forzado']=[pg.url,msgs()]; shot(pg,'46_reposicion_temporal_rechazada')
# acta
r=ctx.request.get(BASE+'/inventario/propiedad/5/acta/')
R['acta']=[r.status,r.headers.get('content-type')]
open('capturas/47_acta_entrega_p5.pdf','wb').write(r.body())
R['items_bd']=q("select i.id_item,i.descripcion_item,i.cantidad,i.valor_unitario,e.nombre_estado,i.id_item_remplazo from items_inventario i join estados e using(id_estado) where id_propiedad=5 order by 1")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r6c.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
