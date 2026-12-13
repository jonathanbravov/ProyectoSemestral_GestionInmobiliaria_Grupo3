from h import *
import json,subprocess
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
def msgs(): return [a.inner_text().strip() for a in pg.query_selector_all('.alert, [role=alert], .invalid-feedback.d-block, .errorlist') if a.inner_text().strip()]
def contrato(url, d, pdf, nombre):
    pg.goto(BASE+url); pg.wait_for_load_state('networkidle')
    for k,v in d.items():
        if pg.eval_on_selector(f'[name={k}]','e=>e.tagName')=='SELECT': pg.select_option(f'[name={k}]',v)
        else: pg.fill(f'[name={k}]',v)
    pg.set_input_files('[name=archivo]',pdf)
    pg.keyboard.press('Tab'); pg.wait_for_timeout(1200)
    if not pg.is_enabled('#revisar-contrato'):
        m=msgs()+[t.inner_text().strip() for t in pg.query_selector_all('[data-validacion]') if t.inner_text().strip()]
        shot(pg,nombre,full=True); return pg.url,['BOTON_DESHABILITADO']+m
    pg.click('#revisar-contrato'); pg.wait_for_timeout(800)
    if pg.is_visible('#confirmar-contrato'):
        pg.click('#confirmar-contrato'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(500)
    m=msgs(); shot(pg,nombre,full=True); return pg.url,m
base={'administrador':'1','porcentaje_comision':'20','fecha_firma':'2026-12-10','fecha_inicio':'2027-01-01','fecha_fin':'2027-12-31','penalizacion':'100','dias_alerta':'30'}
R['adm_tradicional']=contrato('/contratos/nuevo/administracion/',{'propiedad':'3',**base},'contrato_v.pdf','39_asignacion_tradicional_rechazada')
R['adm_temporal']=contrato('/contratos/nuevo/administracion/',{'propiedad':'11',**base},'contrato_v.pdf','40_asignacion_temporal_registrada')
R['adm_bd']=q("select c.id_contrato,d.id_propiedad,a.* from contratos c join documentos d using(id_documento) join contrato_administracion a using(id_contrato) order by 1")
def item(pid,d,nombre):
    pg.goto(BASE+f'/inventario/propiedad/{pid}/item/nuevo/'); pg.wait_for_load_state('networkidle')
    for k,v in d.items():
        if pg.eval_on_selector(f'[name={k}]','e=>e.tagName')=='SELECT':
            o=[x for x in pg.eval_on_selector_all(f'[name={k}] option','os=>os.map(o=>[o.value,o.textContent.trim()])') if x[1]==v][0][0]; pg.select_option(f'[name={k}]',o)
        else: pg.fill(f'[name={k}]',v)
    pg.wait_for_timeout(400); pg.click('form button.btn-primary >> nth=-1'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(300)
    shot(pg,nombre); return [pg.url,msgs()]
R['i1']=item(11,{'descripcion':'Sofá de tres plazas','categoria':'Mobiliario','cantidad':'1','valor_unitario':'350','estado':'Nuevo','fecha_adquisicion':'2026-11-02','fecha_incorporacion':'2026-11-03','observaciones':'Verificación RF-35'},'41_item_sofa')
R['i2']=item(11,{'descripcion':'Televisor 50 pulgadas','categoria':'Equipamiento','cantidad':'2','valor_unitario':'420','estado':'Bueno','fecha_adquisicion':'2026-11-02','fecha_incorporacion':'2026-11-03','observaciones':'Verificación RF-35'},'42_item_tv')
R['items_bd']=q("select id_item, descripcion_item, cantidad, valor_unitario from items_inventario where id_propiedad=11 order by 1")
pg.goto(BASE+'/inventario/propiedad/11/'); pg.wait_for_load_state('networkidle'); shot(pg,'43_inventario_temporal')
R['btns_inv']=[x.inner_text().strip() for x in pg.query_selector_all('main a, main button')][:30]
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r6.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
