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
    shot(pg,nombre+'_resumen',full=False)
    if pg.is_visible('#confirmar-contrato'):
        pg.click('#confirmar-contrato'); pg.wait_for_load_state('networkidle'); pg.wait_for_timeout(500)
    m=msgs(); shot(pg,nombre,full=False); return pg.url,m
# A superpuesto en propiedad 1
R['superpuesto']=contrato('/contratos/nuevo/arrendamiento/',{'propiedad':'1','inquilino':'1','fecha_firma':'2026-12-01','fecha_inicio':'2026-12-15','fecha_fin':'2027-12-14','pago_mensual':'500','garantia':'500','dia_pago':'5','dias_alerta':'30'},'contrato_v.pdf','20_contrato_superpuesto_rechazado')
R['n_contratos_p1']=q("select count(*) from contratos c join documentos d using(id_documento) where d.id_propiedad=1")
# B registro valido en propiedad 3
R['registro']=contrato('/contratos/nuevo/arrendamiento/',{'propiedad':'3','inquilino':'1','fecha_firma':'2026-12-10','fecha_inicio':'2026-12-15','fecha_fin':'2027-12-14','pago_mensual':'600','garantia':'600','dia_pago':'10','dias_alerta':'30'},'contrato_v.pdf','21_contrato_registrado')
pg.goto(BASE+'/contratos/'); pg.wait_for_load_state('networkidle'); shot(pg,'22_contratos_listado')
R['listado']=[r.inner_text().replace('\n',' | ')[:160] for r in pg.query_selector_all('table tbody tr')]
# C renovacion contrato 1
R['renovacion']=contrato('/contratos/1/renovar/',{'fecha_firma':'2026-12-12','fecha_inicio':'2027-01-03','fecha_fin':'2028-01-02','pago_mensual':'470','garantia':'470','dia_pago':'5','dias_alerta':'30'},'renov_v.pdf','23_contrato_renovado')
pg.wait_for_timeout(300)
R['renov_url']=pg.url
R['contratos_bd']=q("select c.id_contrato, d.id_propiedad, c.id_contrato_renueva, c.fecha_inicio, c.fecha_fin, c.renueva, a.pago_mensual from contratos c join documentos d using(id_documento) left join contrato_arrendamiento a using(id_contrato) order by 1")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r3.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
