from h import *
import json,subprocess,re
def q(s): return subprocess.run(['docker','exec','swgi-db-1','psql','-U','swgi','-d','inmobiliaria','-tAc',s],capture_output=True,text=True).stdout.strip()
R={}
p,b=nav(); ctx,pg=login(b,'propietario@swgi.test')
for c in (4,1):
    pg.goto(BASE+f'/contratos/{c}/'); pg.wait_for_load_state('networkidle')
    t=pg.inner_text('main'); R[f'detalle_{c}']=t[:1500]; shot(pg,f'24_contrato_{c}_historial')
pg.goto(BASE+'/propiedades/1/'); pg.wait_for_load_state('networkidle'); shot(pg,'25_ficha_p1_contratos')
R['ficha_p1']=[r.inner_text().replace('\n',' | ')[:200] for r in pg.query_selector_all('table tbody tr')]
# POST forzado de contrato superpuesto (servidor)
pg.goto(BASE+'/contratos/nuevo/arrendamiento/'); tok=pg.eval_on_selector('input[name=csrfmiddlewaretoken]','e=>e.value')
r=ctx.request.post(BASE+'/contratos/nuevo/arrendamiento/',multipart={'csrfmiddlewaretoken':tok,'propiedad':'3','inquilino':'1','fecha_firma':'2026-12-12','fecha_inicio':'2027-03-01','fecha_fin':'2027-09-01','pago_mensual':'500','garantia':'500','dia_pago':'5','dias_alerta':'30','confirmar_resumen':'on','archivo':{'name':'c.pdf','mimeType':'application/pdf','buffer':open('contrato_v.pdf','rb').read()}},headers={'Referer':BASE+'/contratos/nuevo/arrendamiento/'},max_redirects=0)
t=re.sub(r'<script.*?</script>','',r.text(),flags=re.S); t=re.sub(r'<[^>]+>',' ',t); t=re.sub(r'\s+',' ',t)
i=t.find('superpuesta'); R['post_forzado']=[r.status, t[max(0,i-120):i+160] if i>=0 else 'SIN MENSAJE']
R['n_contratos_p3']=q("select count(*) from contratos c join documentos d using(id_documento) where d.id_propiedad=3")
print(json.dumps(R,ensure_ascii=False,indent=1)); json.dump(R,open('r3b.json','w'),ensure_ascii=False,indent=1)
b.close();p.stop()
