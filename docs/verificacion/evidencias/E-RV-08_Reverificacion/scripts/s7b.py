from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav()
def msgs(pg): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
# pedro registra gasto con comprobante en su propiedad 13
ctx,pg=login(b,'pedro.salas@swgi.test'); R['pedro_login']=pg.url
pg.goto(BASE+'/movimientos/registrar/?desde_propiedad=13&tipo=EGRESO'); pg.wait_for_load_state('networkidle')
v=[o for o in pg.eval_on_selector_all('#id_categoria option','os=>os.map(o=>[o.value,o.textContent.trim()])') if o[1].endswith('Luz')][0][0]
pg.select_option('#id_categoria',v); pg.fill('#id_fecha_efectiva','2026-12-11'); pg.fill('#id_monto','18.90'); pg.fill('#id_descripcion','Luz diciembre Pedro')
pg.select_option('#id_tipo_documento','COMPROBANTE_PAGO'); pg.fill('#id_numero_documento','TRF-PEDRO-1'); pg.set_input_files('#id_archivo','comprobante_v.pdf'); pg.wait_for_timeout(1200)
pg.click('form.swgi-form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['pedro_gasto']=[pg.url,msgs(pg)]
docp=q("select id_documento from documentos where id_propiedad=13 order by 1 desc limit 1"); R['doc_pedro']=docp
movp=q("select id_movimiento from movimientos_financieros where id_propiedad=13 order by 1 desc limit 1")
# pedro intenta recursos de laura
urls=['/propiedades/1/','/contratos/1/','/documentos/1/descargar/','/documentos/6/descargar/','/movimientos/pagos/3/recibo/','/movimientos/pagos/3/recibo/?pdf=1','/inventario/propiedad/5/','/inventario/propiedad/5/acta/','/movimientos/11/adjuntar/','/inventario/item/6/']
R['pedro_a_laura']={u:ctx.request.get(BASE+u,max_redirects=0).status for u in urls}
pg.goto(BASE+'/documentos/6/descargar/'); shot(pg,'50_otro_propietario_comprobante_denegado',full=False)
pg.goto(BASE+'/propiedades/'); pg.wait_for_load_state('networkidle'); shot(pg,'51_otro_propietario_solo_sus_propiedades')
R['pedro_lista']=[r.inner_text().split('\n')[0] for r in pg.query_selector_all('table tbody tr')]
R['pedro_propio_doc']=ctx.request.get(BASE+f'/documentos/{docp}/descargar/',max_redirects=0).status
ctx.close()
# laura autoriza a carlos
ctx,pg=login(b,'propietario@swgi.test')
pg.goto(BASE+'/gestion-contable/'); pg.wait_for_load_state('networkidle')
pg.fill('[name=email]','contador@swgi.test'); pg.click('form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
R['autoriza']=msgs(pg); shot(pg,'52_propietario_autoriza_contador',full=False)
R['laura_doc_pedro']=ctx.request.get(BASE+f'/documentos/{docp}/descargar/',max_redirects=0).status
R['laura_doc_propio']=ctx.request.get(BASE+'/documentos/6/descargar/',max_redirects=0).status
ctx.close()
# carlos
ctx,pg=login(b,'contador@swgi.test')
pg.goto(BASE+'/gestion-contable/'); pg.wait_for_load_state('networkidle'); shot(pg,'53_contador_elige_propietario',full=False)
R['contador_opciones']=[(a.inner_text().strip(),a.get_attribute('href')) for a in pg.query_selector_all('main a, main button')]
f=pg.query_selector('form[action*="/gestion-contable/seleccionar/1/"] button') or pg.query_selector('a[href*="/gestion-contable/seleccionar/1/"]')
f.click(); pg.wait_for_load_state('networkidle')
pg.goto(BASE+'/propiedades/12/'); pg.wait_for_load_state('networkidle'); shot(pg,'54_contador_ficha_inactiva_sin_activar')
R['contador_p12_boton']=pg.query_selector('form[action$="/propiedades/12/activar/"]') is not None
R['contador_p12_texto']=pg.inner_text('main')[:300]
tok=pg.eval_on_selector('input[name=csrfmiddlewaretoken]','e=>e.value') if pg.query_selector('input[name=csrfmiddlewaretoken]') else ctx.cookies()[0]['value']
ck=[c['value'] for c in ctx.cookies() if c['name']=='csrftoken']
hdr={'Referer':BASE+'/propiedades/12/','X-CSRFToken':ck[0] if ck else ''}
R['contador_post_activar']=ctx.request.post(BASE+'/propiedades/12/activar/',headers=hdr,max_redirects=0).status
R['estado_p12']=q("select e.nombre_estado from propiedades p join estados e using(id_estado) where id_propiedad=12")
urls_c=['/usuarios/','/usuarios/nuevo/','/catalogos/','/propiedades/nueva/','/propiedades/1/editar/','/propiedades/1/modalidad/','/movimientos/categorias/','/solicitudes/']
R['contador_restringido']={u:ctx.request.get(BASE+u,max_redirects=0).status for u in urls_c}
urls_ok=['/propiedades/1/','/contratos/1/','/documentos/6/descargar/','/movimientos/','/movimientos/nuevo/','/inventario/propiedad/5/']
R['contador_permitido']={u:ctx.request.get(BASE+u,max_redirects=0).status for u in urls_ok}
urls_p=['/propiedades/13/',f'/documentos/{docp}/descargar/',f'/movimientos/{movp}/adjuntar/','/gestion-contable/seleccionar/5/']
R['contador_a_pedro']={u:ctx.request.get(BASE+u,max_redirects=0).status for u in urls_p}
pg.goto(BASE+'/usuarios/'); shot(pg,'55_contador_usuarios_403',full=False)
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r7b.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
