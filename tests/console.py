"""Browser verification against an actual emulator/Beam/Spark database on loopback."""
from pathlib import Path
import os,sys,shutil
from playwright.sync_api import sync_playwright,expect

def run():
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"))
        page=b.new_page(viewport=dict(width=1440,height=1040))
        page.set_default_timeout(7000)
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto('http://127.0.0.1:8770')
        page.wait_for_selector('.stat')
        api=page.request.get("http://127.0.0.1:8770/api/state").json()
        assert api['mode']=='integrated' and api['balance']['matched'] and api['spark_windows']
        expect(page.locator('.marker')).to_have_count(len(api['vehicles']))
        def nav(label):page.locator('nav button').filter(has_text=label).first.click()
        def capture(label):
            if '--capture' in sys.argv:
                page.evaluate("document.fonts.ready")
                page.screenshot(path='docs/'+label+'.png',full_page=True)
        marker=page.get_by_role('button',name='W1-01',exact=True)
        marker.focus()
        page.keyboard.press("Space")
        page.get_by_text('Route details').click()
        expect(page.locator('.popup')).to_contain_text('reporting')
        capture('route')
        page.keyboard.press('Escape')
        expect(page.locator('.popup')).to_have_count(0)
        nav('Pipelines')
        page.locator('.nodes button').filter(has_text='Beam').click()
        expect(page.locator('.stageinfo')).to_contain_text(str(api['run']['rejects'])+' schema rejects')
        expect(page.locator('tbody tr').first).to_contain_text('Spark')
        capture('integrated')
        page.get_by_label('History route').select_option('M1')
        page.get_by_label('History interval').select_option('15')
        expect(page.locator('tbody tr')).to_have_count(3)
        page.locator('.plot').focus()
        page.keyboard.press('ArrowLeft')
        expect(page.locator('.tip')).to_be_visible()
        if '--axe' in sys.argv:
            page.evaluate(Path(os.environ.get("AXE_JS","work/axe/node_modules/axe-core/axe.min.js")).read_text()+"\n; true")
            for label in ('Overview','Pipelines','Analytics','Assistant','Incidents','Data quality','Evaluation','Settings'):
                nav(label)
                violations=page.evaluate("""async()=> (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(x=>[x.id,x.nodes.length,x.nodes[0].target])""")
                print(label,violations,flush=True)
                errors.extend(violations)
        assert not errors, errors
        print('Integrated console passed',api['balance'])
        b.close()
if __name__=='__main__':run()
