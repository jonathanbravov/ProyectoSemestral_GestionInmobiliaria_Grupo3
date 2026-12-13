from h import *
import sys
p,b=nav(); ctx,pg=login(b,sys.argv[1])
for u in sys.argv[2:]:
    pg.goto(BASE+u); pg.wait_for_load_state('networkidle'); print('##',u,'->',pg.url)
    for c in campos(pg):
        if c[1]=='csrfmiddlewaretoken': continue
        opts=''
        if c[0]=='SELECT': opts=pg.eval_on_selector(f'[name="{c[1]}"]','e=>[...e.options].slice(0,8).map(o=>o.value+":"+o.textContent.trim()).join(" | ")')
        print('  ',c[1],c[2],opts[:300])
    print('  btns:',[x.inner_text().strip() for x in pg.query_selector_all('main button, main a.btn')][:15])
b.close();p.stop()
