"""Regressionstests für die Darstellungsschicht (Glas, Symbole, Hintergründe).

1. Glas-Optik: Beim Navigieren zwischen Bereichen dürfen sich keine Brechungsfilter ansammeln (Speicher).
2. Kontrast: „Start“ unter dem Markennamen hat auf der Auswahlplatte mindestens 4,5 : 1 (Dunkel, Navy).
3. Reader: kein Liquid Glass (keine Hintergrundfilter an Leiste, Dock, Gesetzesansicht).
4. WebKit (iPhone/iPad, emuliert): Inhaltsblöcke ohne Hintergrundfilter (GPU-Speicher → Scroll-Springen,
   Neuladen der Seite beim Import); Kopfzeile/Navigation behalten ihr Glas.
5. Normwechsel mit ‹ › bzw. im Inhaltsverzeichnis hält die Auswahl an ihrer Bildschirmposition.
6. Import: Sicherungen älterer Versionen (.rubrum und JSON) werden übernommen.
7. Speichern: erst nach dem nächsten Bild, gebündelt; sofort beim Verlassen der Seite (pagehide).
8. Suche: Suchindex wird im Leerlauf vorbereitet (erster Tastendruck ohne Neuaufbau).
9. Scrollen (Chromium): Blockfilter ruhen während des Scrollens und sind danach wieder vollständig da.
10. Auswahllisten haben einen zugänglichen Namen (VoiceOver).
11. Bereichswechsel: kein erzwungenes Layout aus der Glas-Optik, kein Formatierer pro Agenda-Eintrag.
12–16. UX-Runde: Navigation/Suche, Lernplan-Checkliste und Lernen-Abschnitte, App-Dialoge mit Rückgängig,
    Tippziele ≥ 44 pt und Dateiknopf, Tastenkürzel.
17. Mehrere PDFs gleichzeitig: jede behält ihre eigene Datei; Prüfen und Ersetzen; Speicherfehler wird erkannt.
18. Vollexport mit falschen PDF-Längen (iOS) lässt sich trotzdem einspielen.
19. Nach Pencil-Markieren scrollt der Finger nativ (iPad/iPhone), ohne Nachführen per scrollBy.
20. PDF-Reader: Lupe neben dem Gesetz sucht im offenen Gesetz.
21. Kein ungewollter Seiten-Zoom in der App-Oberfläche; Reader behält sein Zoomen.
22. Komfort: Vollexport wird probegelesen (unvollständige PDF → Warnung), Backup-Stand mit Hinweispunkt und
    „Nicht mehr erinnern“, Gegenüberstellung beim Ersetzen mit „Erst sichern, dann ersetzen“, Speicherbelegung.
23. Komfort: Skript löschen lässt sich 8 s rückgängig machen (PDF und Anmerkungen gleich); danach bzw. nach Neuladen
    keine verwaiste PDF. Reader-Werkzeugleiste hat „Wiederholen“.
24. Komfort: Zuletzt geöffnet (Suchfeld, iPhone-Lupe, Weiterlesen), Timer-Ende als Blatt und im Tab-Titel,
    Zahl fälliger Karten an „Lernen“, Suche findet Notizen und Skriptnamen.
25. Komfort: Waagerechtes Wischen mit dem Finger wechselt die Norm; senkrechtes Scrollen, schräges Wischen,
    kurze Wege und der Pencil-Markiermodus lösen nichts aus.

Run with Python, Playwright and a local Chromium (env CHROMIUM).
"""
import os, re, shutil
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

LAW = "\n".join(f"§ {i} Norm {i}\n(1) Text der Norm {i}." for i in range(1, 6))
ADD_LAW = "txt => { const id='l'+uid(); S.laws.push({id,name:'Testgesetz',paras:parse(txt)}); cur=id; view='read'; save(); draw(); }"


def lum(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = rgb
    return .2126 * ch(r) + .7152 * ch(g) + .0722 * ch(b)


def check_no_filter_growth(browser, url):
    page = browser.new_page(viewport={"width": 1180, "height": 820})
    page.goto(url); page.wait_for_timeout(1000); page.evaluate(ADD_LAW, LAW)
    counts = []
    for _ in range(3):
        for route in ("start", "woche", "lernen", "links", "faecher", "lesen"):
            page.evaluate(f"location.hash='#{route}'"); page.wait_for_timeout(200)
        counts.append(page.evaluate("document.querySelectorAll('filter[id^=rb-lgr]').length"))
    page.close()
    assert counts[0] == counts[-1], f"Filter wachsen beim Navigieren: {counts}"


def check_brand_contrast(browser, url):
    for theme in ("dunkel", "mittel"):
        page = browser.new_page(viewport={"width": 820, "height": 1180}, color_scheme="dark")
        page.goto(url + "#start"); page.wait_for_timeout(1000)
        page.evaluate(f"document.documentElement.dataset.theme='{theme}'"); page.wait_for_timeout(200)
        fg = page.evaluate("getComputedStyle(document.querySelector('#brand-home .rb-current')).color")
        box = page.locator('#brand-home .rb-current').bounding_box()
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(page.screenshot(clip={"x": box["x"] + box["width"] + 2, "y": box["y"], "width": 4, "height": box["height"]}))).convert("RGB")
        bg = img.getpixel((1, img.height // 2))
        nums = [float(v) for v in re.findall(r"[\d.]+", fg.replace("srgb", ""))[:3]]
        text = tuple(int(round(v * 255)) if fg.startswith("color(") else int(v) for v in nums)
        l1, l2 = sorted((lum(text), lum(bg)), reverse=True)
        ratio = (l1 + .05) / (l2 + .05)
        page.close()
        assert ratio >= 4.5, f"Kontrast „Start“ in {theme}: {ratio:.2f}:1"


def check_reader_without_glass(browser, url):
    page = browser.new_page(viewport={"width": 1180, "height": 820})
    page.goto(url); page.wait_for_timeout(800)
    import base64, io
    from reportlab.pdfgen.canvas import Canvas
    s = io.BytesIO(); c = Canvas(s, pagesize=(595, 842)); c.drawString(60, 760, "Seite"); c.showPage(); c.save()
    page.evaluate("""async enc => { view='skr'; const b=Uint8Array.from(atob(enc),c=>c.charCodeAt(0));
        await skAdd([new File([b],'S.pdf',{type:'application/pdf'})]); await skOpen(S.scripts[0].id); }""", base64.b64encode(s.getvalue()).decode())
    page.wait_for_selector(".pg .ink-overlay")
    page.evaluate("document.documentElement.style.setProperty('--liquid',1);document.documentElement.style.setProperty('--paper-glass',1)")
    filters = page.evaluate("[...document.querySelectorAll('#sv .svb,#sv .ink-dock')].map(e=>[getComputedStyle(e).backdropFilter,getComputedStyle(e,'::before').content])")
    page.close()
    assert all(f == "none" and pc in ("none", "normal") for f, pc in filters), f"Glas im Reader: {filters}"


LONG = "\n".join(f"§ {i} Norm {i}\n(1) " + "Langer Satz zur Prüfung des Scrollens. " * 160 for i in range(1, 8))
NO_BLINK = "Object.defineProperty(navigator,'userAgentData',{get:()=>undefined,configurable:true})"
BLOCKS = "#m :is(.para,.rb-law-paper,.rb-card,.phone-section)"


def check_webkit_blocks_without_backdrop(browser, url):
    ctx = browser.new_context(viewport={"width": 393, "height": 852}, is_mobile=True, has_touch=True)
    ctx.add_init_script(NO_BLINK)
    page = ctx.new_page(); page.goto(url); page.wait_for_timeout(1000)
    page.evaluate(ADD_LAW, LONG); page.evaluate("document.documentElement.style.setProperty('--paper-glass',1)"); page.wait_for_timeout(400)
    blocks = page.evaluate(f"""[...document.querySelectorAll('{BLOCKS}')].map(e=>getComputedStyle(e,'::before').backdropFilter||getComputedStyle(e,'::before').webkitBackdropFilter||'none')""")
    bar = page.evaluate("getComputedStyle(document.querySelector('#phone-nav'),'::before').backdropFilter")
    marked = page.evaluate("document.querySelectorAll('[data-lg-backdrop]').length")
    ctx.close()
    assert blocks and all(b == "none" for b in blocks) and marked == 0, f"Hintergrundfilter auf Blöcken: {marked} / {set(blocks)}"
    assert bar and bar != "none", f"Navigation ohne Glas: {bar}"


def check_norm_switch_keeps_position(browser, url):
    for vp in ({"width": 393, "height": 852}, {"width": 1180, "height": 820}):
        page = browser.new_page(viewport=vp)
        page.goto(url); page.wait_for_timeout(1000); page.evaluate(ADD_LAW, LONG)
        page.evaluate("scrollTo(0,0)"); page.wait_for_timeout(200)
        top = lambda: page.evaluate("Math.round(document.querySelector('#m .norm-nav').getBoundingClientRect().top)")
        before = top()
        page.evaluate("document.querySelector('#m .norm-nav button[aria-label=\"Nächste Norm\"]').click()"); page.wait_for_timeout(300)
        after_next, key = top(), page.evaluate("document.querySelector('#m .norm-nav strong').textContent")
        focus = page.evaluate("document.activeElement?.getAttribute('aria-label')")
        page.evaluate("const t=document.querySelector('#toc');t.open=true;t.dispatchEvent(new Event('toggle'))"); page.wait_for_timeout(200)
        toc_before = page.evaluate("Math.round(document.querySelector('#toc').getBoundingClientRect().top)")
        page.evaluate("document.querySelectorAll('#toc .tr')[4].click()"); page.wait_for_timeout(300)
        toc_after = page.evaluate("Math.round(document.querySelector('#toc').getBoundingClientRect().top)")
        key2 = page.evaluate("document.querySelector('#m .norm-nav strong').textContent")
        page.close()
        assert key == "§ 2" and abs(after_next - before) <= 1, f"{vp['width']}px: ‹ › springt ({before} → {after_next}, {key})"
        assert key2 == "§ 5" and abs(toc_after - toc_before) <= 1, f"{vp['width']}px: Inhaltsverzeichnis springt ({toc_before} → {toc_after}, {key2})"


def check_legacy_import(browser, url):
    import base64, io, json
    from reportlab.pdfgen.canvas import Canvas
    s = io.BytesIO(); c = Canvas(s, pagesize=(595, 842)); c.drawString(60, 760, "Alt"); c.showPage(); c.save()
    pdf = base64.b64encode(s.getvalue()).decode()
    law = {"id": "lalt", "name": "Altgesetz", "paras": [{"key": "§ 1", "text": "§ 1 Alt\n(1) Text."}]}
    files = {
        "gesetze-export-alt.json": json.dumps({"laws": [law], "marks": {}, "cn": []}),          # Format vom 15.11.
        "gesetze-vollexport-alt.json": json.dumps({"laws": [law], "marks": {}, "scripts": [{"id": "salt", "name": "Altskript"}],
                                                   "_pdfs": [{"id": "salt", "data": pdf}]}),        # JSON-Vollexport mit PDF (16.11.)
    }
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "rubrum-import"; tmp.mkdir(exist_ok=True)
    problems = []
    for name, body in files.items():
        (tmp / name).write_text(body, encoding="utf-8")
        page = browser.new_page(viewport={"width": 393, "height": 852}); page.on("dialog", lambda d: d.accept())
        page.goto(url); page.wait_for_timeout(1000)
        page.evaluate("modal('restore')"); page.set_input_files("#xf", str(tmp / name)); page.locator("#xi").click()
        try: page.locator("dialog.rb-confirm[open] button.p").click(timeout=5000)   # App-Dialog „Ersetzen“
        except Exception: pass
        page.wait_for_function("S.laws.some(l=>l.name==='Altgesetz')||/nicht durchgeführt/.test(document.querySelector('#me').textContent)", timeout=20000)
        got = page.evaluate("[S.laws.map(l=>l.name).join(),(S.scripts||[]).length,document.querySelector('#me').textContent]")
        page.close()
        if got[0] != "Altgesetz" or ("vollexport" in name and got[1] != 1): problems.append(f"{name}: {got}")
    assert not problems, "; ".join(problems)


COUNT = """() => { window.__n=0; const JS=JSON.stringify; JSON.stringify=function(v,...a){ if(v===S) __n++; return JS.call(this,v,...a) } }"""


def check_save_after_paint(browser, url):
    page = browser.new_page(viewport={"width": 393, "height": 852})
    page.goto(url); page.wait_for_timeout(1000); page.evaluate(ADD_LAW, LAW); page.wait_for_timeout(400)
    page.evaluate(COUNT)
    sync_n = page.evaluate("() => { applyHl(1,{k:law().paras[0].key,s:2,e:8},true); save(); save(); return __n }")
    page.wait_for_timeout(400)
    later_n = page.evaluate("__n")
    stored = page.evaluate("JSON.parse(localStorage.getItem('gesetzeapp.v1')).marks[cur][law().paras[0].key].hl.length")
    page.evaluate("__n=0")
    hide_n = page.evaluate("() => { S.cn=['x']; save(); window.dispatchEvent(new Event('pagehide')); return __n }")
    page.close()
    assert sync_n == 0, f"Speichern blockiert die Eingabe ({sync_n}× serialisiert vor dem Bild)"
    assert later_n == 1 and stored == 1, f"Gebündeltes Speichern fehlerhaft (Schreibvorgänge {later_n}, gespeichert {stored})"
    assert hide_n == 1, f"pagehide schreibt nicht sofort ({hide_n})"


def check_search_warm(browser, url):
    page = browser.new_page(viewport={"width": 393, "height": 852})
    page.goto(url); page.wait_for_timeout(800); page.evaluate(ADD_LAW, LONG); page.reload(); page.wait_for_timeout(3500)
    misses = page.evaluate("""() => { let n=0; const f=window.sentenceDisplay; window.sentenceDisplay=t=>{n++;return f(t)};
        const hits=lawMatches(law(),'Satz').length; window.sentenceDisplay=f; return [n,hits] }""")
    page.close()
    assert misses[1] > 0 and misses[0] == 0, f"Suchindex nicht vorbereitet ({misses[0]} Normen beim ersten Tastendruck neu gefaltet)"


def check_scroll_calm(browser, url):
    page = browser.new_page(viewport={"width": 1180, "height": 820})
    page.goto(url); page.wait_for_timeout(800); page.evaluate(ADD_LAW, LONG)
    page.evaluate("lawListStart=0; draw(); scrollTo(0,0); document.documentElement.style.setProperty('--paper-glass',.5)"); page.wait_for_timeout(500)
    F = "() => [...document.querySelectorAll('#m [data-lg-backdrop]')].filter(e=>getComputedStyle(e,'::before').backdropFilter!=='none').length"
    rest = page.evaluate(F)
    page.evaluate("() => { window.__during=null; addEventListener('scroll', () => requestAnimationFrame(() => { if(__during===null) __during=[...document.querySelectorAll('#m [data-lg-backdrop]')].filter(e=>getComputedStyle(e,'::before').backdropFilter!=='none').length }), {once:true}) }")
    page.mouse.move(600, 400); page.mouse.wheel(0, 300); page.wait_for_function("__during!==null", timeout=3000)
    during = page.evaluate("__during")
    page.wait_for_timeout(400)
    after = page.evaluate(F)
    page.evaluate("scrollTo(0,0)"); page.wait_for_timeout(30)
    jump = page.evaluate("document.documentElement.hasAttribute('data-lg-scrolling')")
    page.close()
    assert rest > 0 and during == 0 and after == rest, f"Blockfilter beim Scrollen: Ruhe {rest}, Scrollen {during}, danach {after}"
    assert not jump, "Einmaliger Sprung (scrollTo) schaltet die Blockfilter ab"


def check_select_names(browser, url):
    page = browser.new_page(viewport={"width": 393, "height": 852}); page.on("dialog", lambda d: d.accept())
    page.goto(url); page.wait_for_timeout(800); page.evaluate(ADD_LAW, LAW)
    page.evaluate("()=>{S.fach.push({id:'fx',name:'Zivilrecht',cp:5,exam:'',log:[]});save()}")
    missing = []
    for v in ("week", "learn", "fach", "sum", "skr"):
        page.evaluate(f"openView('{v}')"); page.wait_for_timeout(200)
        page.evaluate("document.querySelectorAll('#m details').forEach(d=>d.open=true)")
        missing += page.evaluate("""v => [...document.querySelectorAll('#m select')].filter(e=>e.getBoundingClientRect().width>0)
            .filter(e=>!(e.labels?.length||e.getAttribute('aria-label')||e.title)).map(e=>v+': '+e.outerHTML.slice(0,60))""", v)
    page.close()
    assert not missing, "Auswahl ohne Namen: " + "; ".join(missing)


def check_view_switch_no_forced_layout(browser, url):
    page = browser.new_page(viewport={"width": 393, "height": 852})
    page.goto(url); page.wait_for_timeout(800); page.evaluate(ADD_LAW, LAW)
    page.evaluate("""()=>{const d=new Date();for(let i=0;i<12;i++){const s=new Date(d.getFullYear(),d.getMonth(),d.getDate()+i%5,9+i%6).getTime();(S.ev.mine||(S.ev.mine=[])).push({id:'e'+i,t:'Termin '+i,s,e:s+3600000,k:'p'})}save()}""")
    page.wait_for_timeout(300)
    page.evaluate("""()=>{ window.__dirty=false; window.__forced=0; window.__fmt=0;
      new MutationObserver(()=>{__dirty=true}).observe(document,{subtree:true,childList:true,attributes:true});
      for(const n of ['offsetWidth','offsetHeight']){const d=Object.getOwnPropertyDescriptor(HTMLElement.prototype,n);
        Object.defineProperty(HTMLElement.prototype,n,{...d,get(){if(__dirty&&/glass-optics|ResizeObserver/.test(new Error().stack)){__forced++}return d.get.call(this)}})}
      const F=Intl.DateTimeFormat; Intl.DateTimeFormat=function(...a){__fmt++;return new F(...a)}; Intl.DateTimeFormat.prototype=F.prototype; }""")
    for v in ("home", "week", "learn", "home", "read", "home"):
        page.evaluate(f"openView('{v}')"); page.wait_for_timeout(250)
    forced, fmt = page.evaluate("[__forced,__fmt]")
    page.close()
    assert forced == 0, f"Glas-Optik erzwingt Layout ({forced}×)"
    assert fmt == 0, f"Datumsformatierer pro Eintrag neu erzeugt ({fmt}×)"


# ---------------------------------------------------------------- UX-Runde
IPHONE = dict(viewport={"width": 393, "height": 852}, is_mobile=True, has_touch=True)
IPAD = dict(viewport={"width": 1180, "height": 820}, is_mobile=True, has_touch=True)
TASKS = """n => { S.fach.push({id:'fx',name:'Zivilrecht',cp:5,exam:'',log:[]}); const d=new Date();
  for(let i=0;i<n;i++) S.tasks.push({id:'t'+i,f:'fx',title:'Aufgabe '+i,due:ymd(new Date(d.getTime()+(i+1)*864e5)),h:2,spent:0,done:false}); save(); draw(); }"""


def check_ux_navigation(browser, url):
    out = []
    for kw in (IPHONE, IPAD):
        page = browser.new_context(**kw).new_page(); page.goto(url); page.wait_for_timeout(800); page.evaluate(ADD_LAW, LAW)
        out.append(page.evaluate("[...document.querySelectorAll('header .seg a')].map(a=>a.textContent).join(',')"))
        if kw is IPHONE:
            phone = page.evaluate("[...document.querySelectorAll('#phone-nav > a')].map(a=>a.textContent.trim()).join(',')")
            menu = page.evaluate("[...document.querySelectorAll('.phone-menu a')].map(a=>a.textContent.trim())")
            page.locator('#phone-search').tap(); page.wait_for_timeout(300)
            picker = page.evaluate("[document.querySelector('dialog[open]')?.getAttribute('aria-label'), document.activeElement?.type]")
        page.context.close()
    assert out[0] == out[1] == 'Skripte,Gesetze,Planer,Lernen,Markierungen,Fächer,Links', f"Reihenfolge: {out}"
    assert phone == 'Skripte,Gesetze,Planer,Lernen' and menu[0] == 'Start', f"iPhone-Leiste {phone} / Mehr {menu}"
    assert picker == ['Gesetze durchsuchen', 'search'], f"iPhone-Suche: {picker}"


def check_ux_plan_and_learn(browser, url):
    page = browser.new_context(**IPHONE).new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate("openView('week')"); page.wait_for_timeout(200)
    empty = page.evaluate("[...document.querySelectorAll('#m .rb-plan-steps li')].map(l=>l.className||'offen')")
    page.evaluate(TASKS, 24); page.evaluate("openView('week')"); page.wait_for_timeout(200)
    ready = page.evaluate("!!document.querySelector('#m .rb-plan-steps')")
    page.evaluate("openView('learn')"); page.wait_for_timeout(300)
    segs = page.evaluate("[...document.querySelectorAll('#m .rb-learn-sections button')].map(b=>b.textContent+':'+b.getAttribute('aria-pressed'))")
    screens = {}
    for name in ('Überblick', 'Fokus', 'Karteikarten'):
        if page.locator(f'#m .rb-learn-sections >> text="{name}"').count():
            page.locator(f'#m .rb-learn-sections >> text="{name}"').tap(); page.wait_for_timeout(150)
            screens[name] = page.evaluate("document.documentElement.scrollHeight/innerHeight")
    exam = page.evaluate("[...document.querySelectorAll('#m .rb-tile-action')].map(b=>b.textContent)")
    page.context.close()
    assert empty == ['offen', 'offen', 'offen', 'rb-step-final'] and not ready, f"Lernplan-Checkliste: {empty} / bereit sichtbar {ready}"
    assert segs[0] == 'Überblick:true' and len(segs) >= 2, f"Abschnitte: {segs}"
    assert all(v <= 2.05 for v in screens.values()), f"Lernen zu lang (Bildschirme): {screens}"
    assert exam == ['Klausur eintragen'], f"Leerer Zustand Klausur: {exam}"


def check_ux_dialogs_undo(browser, url):
    page = browser.new_context(**IPAD).new_page(); natives = []
    page.on('dialog', lambda d: (natives.append(d.type), d.dismiss()))
    page.goto(url); page.wait_for_timeout(800); page.evaluate(TASKS, 2)
    page.evaluate("openView('week')"); page.wait_for_timeout(200)
    page.locator('#m button[aria-label="Aufgabe löschen: Aufgabe 0"]').click(); page.wait_for_timeout(150)
    focus_cancel = page.evaluate("document.activeElement?.textContent")
    page.locator('dialog.rb-confirm[open] button.p').click(); page.wait_for_timeout(200)
    after_delete = page.evaluate("S.tasks.map(t=>t.id).join()")
    page.locator('#ts button', has_text='Rückgängig').click(); page.wait_for_timeout(200)
    after_undo = page.evaluate("S.tasks.map(t=>t.id).join()")
    page.context.close()
    assert not natives, f"Browser-Dialog benutzt: {natives}"
    assert focus_cancel == 'Abbrechen', f"Sicherer Standard nicht fokussiert: {focus_cancel}"
    assert after_delete == 't1' and after_undo == 't0,t1', f"Rückgängig: {after_delete} → {after_undo}"


def check_ux_targets_and_file(browser, url):
    page = browser.new_context(**IPAD).new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LAW); page.evaluate(TASKS, 3)
    page.evaluate("()=>{const L=law();applyHl(1,{k:L.paras[0].key,s:2,e:10},true)}"); page.wait_for_timeout(300)
    small = []
    for v in ('week', 'sum'):
        page.evaluate(f"openView('{v}')"); page.wait_for_timeout(300)
        small += page.evaluate("""v => [...document.querySelectorAll('#m input[type=checkbox], #m a.mark-link')].filter(e=>e.getBoundingClientRect().width>0).filter(e=>{
            e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect(),cx=b.left+b.width/2,cy=b.top+b.height/2;
            const hit=([x,y])=>{const h=document.elementFromPoint(cx+x,cy+y);return h===e||e.contains(h)||(e.labels&&[...e.labels].some(l=>l===h||l.contains(h)))};
            if(!hit([0,0]))return false;   // nicht erreichbar (verdeckt/eingeklappt) – kein Tippziel
            return ![[-20,0],[20,0],[0,-20],[0,20]].every(hit)}).map(e=>v+':'+(e.getAttribute('aria-label')||e.textContent).slice(0,30))""", v)
    page.evaluate("openView('skr')"); page.wait_for_timeout(300)
    native = page.evaluate("[...document.querySelectorAll('#m input[type=file]')].map(i=>i.getBoundingClientRect().width)")
    with page.expect_file_chooser(timeout=3000) as fc: page.locator('#m .rb-file-button').first.click()
    page.context.close()
    assert not small, f"Tippziele unter 44 pt: {small[:5]}"
    assert native and all(w <= 1 for w in native) and fc.value, f"Dateiknopf: native Breiten {native}"


def check_ux_shortcuts(browser, url):
    page = browser.new_context(**IPAD).new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LAW); page.evaluate("go(cur,law().paras[1].key)"); page.wait_for_timeout(200); page.evaluate("document.activeElement.blur()")
    key = lambda: page.evaluate("document.querySelector('#m .norm-nav strong')?.textContent")
    a = key(); page.keyboard.press('Meta+ArrowRight'); page.wait_for_timeout(200); b = key()
    page.keyboard.press('Shift+Slash'); page.wait_for_timeout(200)
    sheet = page.evaluate("document.querySelector('dialog.rb-keys[open] h2')?.textContent")
    page.context.close()
    assert (a, b) == ('§ 2', '§ 3'), f"⌘→: {a} → {b}"
    assert sheet == 'Tastenkürzel', f"Übersicht: {sheet}"


# ---------------------------------------------------------------- Skript-PDFs: Mehrfach-Upload, Ersetzen, Rettung
def _pdf(label, pages):
    import io
    from reportlab.pdfgen.canvas import Canvas
    s = io.BytesIO(); c = Canvas(s, pagesize=(595, 842))
    for i in range(pages): c.setFont('Helvetica', 28); c.drawString(60, 760, f'{label} Seite {i+1}'); c.showPage()
    c.save(); return s.getvalue()

UPLOAD = """async list => { ini(); const files=list.map(([n,b])=>new File([Uint8Array.from(atob(b),c=>c.charCodeAt(0))],n+'.pdf',{type:'application/pdf'})); await skAdd(files); }"""
PAGES = """async () => { const out=[]; for(const s of S.scripts){ const r=await scriptRecord(s.id); const t=loadPdf(await r.blob.arrayBuffer()); const p=await t.promise; out.push([s.name,s.pages,p.numPages]); await t.destroy(); } return out; }"""


def check_pdf_upload_and_replace(browser, url):
    import base64
    b64 = lambda b: base64.b64encode(b).decode()
    docs = [('Alpha', 2), ('Beta', 3), ('Gamma', 4)]
    page = browser.new_context(**IPAD).new_page(); page.on('dialog', lambda d: d.accept())
    page.goto(url); page.wait_for_timeout(800)
    page.evaluate(UPLOAD, [[n, b64(_pdf(n, k))] for n, k in docs])
    stored = page.evaluate(PAGES)
    # iOS-Fehlerbild nachstellen: gespeicherte PDF von „Beta“ zeigt auf „Alpha“
    page.evaluate("""async()=>{const a=await scriptRecord(S.scripts[0].id),b=S.scripts[1];await dbRun(dbName,'f','readwrite',st=>st.put({blob:a.blob,th:''},b.id))}""")
    page.evaluate("openView('skr')"); page.wait_for_timeout(300)
    page.locator('#m button', has_text='PDFs prüfen').click(); page.wait_for_timeout(1200)
    report = page.evaluate("document.querySelector('dialog.rb-confirm[open] p')?.textContent||''")
    page.locator('dialog.rb-confirm[open] button.p').click(); page.wait_for_timeout(200)
    with page.expect_file_chooser() as fc: page.locator('#m button[aria-label="PDF ersetzen: Beta"]').click()
    tmp = Path(os.environ.get("TMPDIR", "/tmp")) / "Beta.pdf"; tmp.write_bytes(_pdf('Beta', 3)); fc.value.set_files(str(tmp))
    page.wait_for_timeout(1500)
    repaired = page.evaluate(PAGES)
    # Speicherfehler beim Hochladen wird erkannt (gespeicherte Bytes ≠ gelesene Bytes)
    page.evaluate("""()=>{const orig=restorePdfs;window.restorePdfs=async e=>{e[0][1].blob=new Blob([new Uint8Array(10)]);return orig(e)}}""")
    page.evaluate(UPLOAD, [['Delta', b64(_pdf('Delta', 1))]])
    names = page.evaluate("S.scripts.map(s=>s.name).join()")
    page.context.close()
    assert stored == [['Alpha', 2, 2], ['Beta', 3, 3], ['Gamma', 4, 4]], f"Mehrfach-Upload: {stored}"
    assert 'Beta' in report and 'Alpha' not in report, f"PDF-Prüfung: {report[:120]}"
    assert repaired == [['Alpha', 2, 2], ['Beta', 3, 3], ['Gamma', 4, 4]], f"PDF ersetzen: {repaired}"
    assert 'Delta' not in names, f"Fehlerhaft gespeicherte PDF wurde übernommen: {names}"


def check_broken_rubrum_recovery(browser, url):
    import base64, json, struct
    b64 = lambda b: base64.b64encode(b).decode()
    docs = [('Alpha', 2), ('Beta', 3), ('Gamma', 4)]
    page = browser.new_context(**IPAD, accept_downloads=True).new_page(); page.on('dialog', lambda d: d.accept())
    page.goto(url); page.wait_for_timeout(800)
    page.evaluate(UPLOAD, [[n, b64(_pdf(n, k))] for n, k in docs])
    raw = bytes(page.evaluate("async()=>{const f=await mkAll();return [...new Uint8Array(await f.arrayBuffer())]}"))
    page.context.close()
    n = struct.unpack('>I', raw[8:12])[0]; head, meta, data = raw[:12], raw[12:12 + n], raw[12 + n:]
    sizes = [p['size'] for p in json.loads(meta)['pdfs']]
    first = data[:sizes[0]]
    variants = {
        'iOS: falsche Bytes': head + meta + first * 3,                    # angegebene Längen ≠ geschriebene Bytes
        'Längen verschoben': head + meta + data + b'\n',                   # zusätzliche Bytes am Ende
        # wie das echte Backup vom 27.11.: Skript 1 verwies auf ein älteres .rubrum, das die richtige PDF enthält
        'altes Backup statt PDF': head + meta + raw + data[sizes[0]:],
    }
    tmp = Path(os.environ.get("TMPDIR", "/tmp")); results = {}
    for name, blob in variants.items():
        f = tmp / f"defekt-{len(results)}.rubrum"; f.write_bytes(blob)
        page = browser.new_context(**IPAD).new_page(); page.on('dialog', lambda d: d.accept()); page.goto(url); page.wait_for_timeout(800)
        page.evaluate("modal('restore')"); page.set_input_files('#xf', str(f)); page.locator('#xi').click()
        try: page.locator('dialog.rb-confirm[open] button.p').click(timeout=8000)
        except Exception: pass
        page.wait_for_timeout(2500)
        results[name] = [page.evaluate("S.scripts.length"), page.evaluate(PAGES) if page.evaluate("S.scripts.length") else [], page.evaluate("document.querySelector('#me')?.textContent||''")]
        page.context.close()
    a, b = results['iOS: falsche Bytes'], results['Längen verschoben']
    assert a[0] == 3 and [x[2] for x in a[1]] == [2, 2, 2], f"Rettung iOS-Backup: {a}"
    assert b[0] == 3 and [x[2] for x in b[1]] == [2, 3, 4], f"Rettung verschobene Längen: {b}"
    c = results['altes Backup statt PDF']
    assert c[0] == 3 and [x[2] for x in c[1]] == [2, 3, 4], f"Rettung eingebettetes Backup: {c}"


def check_pencil_then_finger_scroll(browser, url):
    """iPad/iPhone (Touch.touchType vorhanden, hier nachgebildet): nach Pencil-Markieren scrollt der Finger nativ."""
    ctx = browser.new_context(**IPAD)
    ctx.add_init_script("Object.defineProperty(Touch.prototype,'touchType',{get(){return 'direct'},configurable:true})")
    page = ctx.new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LONG); page.evaluate("lawListStart=0;normFocus=null;lawColor=1;draw();scrollTo(0,400)"); page.wait_for_timeout(300)
    cdp = ctx.new_cdp_session(page)
    x, y = page.evaluate("(()=>{for(let yy=150;yy<innerHeight-150;yy+=10)for(const xx of [innerWidth*0.4,innerWidth*0.55]){const h=document.elementFromPoint(xx,yy);if(h?.closest?.('#m .txt[data-law-key]'))return [xx,yy]}return null})()"); x -= 60
    pen = lambda k, xx: cdp.send("Input.dispatchMouseEvent", {"type": k, "pointerType": "pen", "x": xx, "y": y, "button": "left", "buttons": int(k != "mouseReleased")})
    pen("mousePressed", x)
    for i in range(10): pen("mouseMoved", x + 12 * i)
    pen("mouseReleased", x + 120); page.wait_for_timeout(400)
    marked = page.evaluate("Object.values(S.marks[cur]||{}).reduce((a,m)=>a+(m.hl?.length||0),0)")
    page.evaluate("()=>{window.__cap=0;const c=Element.prototype.setPointerCapture;Element.prototype.setPointerCapture=function(...a){__cap++;return c.apply(this,a)}}")
    y0 = page.evaluate("scrollY")
    fx, fy = page.evaluate("(()=>{for(let yy=150;yy<innerHeight-150;yy+=10)for(const xx of [innerWidth*0.4,innerWidth*0.55]){const h=document.elementFromPoint(xx,yy);if(h?.closest?.('#m .txt[data-law-key]'))return [xx,yy]}return null})()"); fy = max(fy, 400)
    tp = lambda k, yy: cdp.send("Input.dispatchTouchEvent", {"type": k, "touchPoints": [] if k == 'touchEnd' else [{"x": fx, "y": yy, "id": 1}]})
    tp('touchStart', fy)
    for i in range(1, 16): tp('touchMove', fy - 15 * i); page.wait_for_timeout(16)
    tp('touchEnd', fy - 225); page.wait_for_timeout(700)
    moved, cap, ta = page.evaluate("scrollY") - y0, page.evaluate("__cap"), page.evaluate("getComputedStyle(document.querySelector('#m .txt[data-law-key]')).touchAction")
    ctx.close()
    assert marked == 1, f"Pencil-Markierung fehlt ({marked})"
    assert cap == 0 and ta != 'none' and 200 <= moved <= 400, f"Finger-Scroll: Capture {cap}, touch-action {ta}, bewegt {moved}"


def check_reader_split_search_scope(browser, url):
    """PDF-Reader mit Gesetz daneben: Lupe „Andere Norm suchen“ wählt das offene Gesetz als Suchbereich vor."""
    import base64
    page = browser.new_context(**IPAD).new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate("""t=>{ini();for(const [id,name] of [['la','Erstgesetz'],['lb','Zweitgesetz']])S.laws.push({id,name,paras:parse(t)});cur='la';save()}""", LAW)
    page.evaluate(UPLOAD, [['Skript', base64.b64encode(_pdf('Skript', 2)).decode()]])
    page.evaluate("async()=>{view='skr';draw();await skOpen(S.scripts[0].id);await new Promise(r=>setTimeout(r,600))}")
    page.evaluate("document.querySelector('#sv button[aria-label=\"Gesetz daneben lesen\"]').click()"); page.wait_for_timeout(300)
    page.evaluate("()=>{const d=document.querySelector('dialog.ink-ref-picker');d.querySelector('select').value='lb';d.querySelector('select').dispatchEvent(new Event('change'))}"); page.wait_for_timeout(200)
    page.evaluate("()=>{const d=document.querySelector('dialog.ink-ref-picker');const b=d.querySelector('[data-norm]');b.click();[...d.querySelectorAll('button')].find(x=>/Nebeneinander/.test(x.textContent)).click()}"); page.wait_for_timeout(500)
    page.evaluate("document.querySelector('#sv button[aria-label=\"Andere Norm suchen\"]').click()"); page.wait_for_timeout(300)
    scope = page.evaluate("document.querySelector('dialog.ink-ref-picker select')?.value")
    page.context.close()
    assert scope == 'lb', f"Suchbereich in der Lupe: {scope!r} statt des offenen Gesetzes 'lb'"


def check_no_page_zoom(browser, url):
    """App-Oberfläche: kein Doppeltipp-/Zwei-Finger-Zoom, Eingabefelder ≥ 16 px (iOS-Fokus-Zoom); Reader zoomt weiter."""
    import base64
    page = browser.new_context(**IPHONE).new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LAW); page.wait_for_timeout(300)
    ta = page.evaluate("[...document.querySelectorAll('#m .txt[data-law-key], #m button, header')].slice(0,5).map(e=>{let a=[];for(let n=e;n&&n!==document.documentElement;n=n.parentElement)a.push(getComputedStyle(n).touchAction);return a.includes('pan-x pan-y')})")
    gesture = page.evaluate("()=>{const e=new Event('gesturestart',{cancelable:true,bubbles:true});document.querySelector('#m').dispatchEvent(e);return e.defaultPrevented}")
    small = page.evaluate("[...document.querySelectorAll('#m input:not([type=checkbox]), header input, #m select')].filter(e=>e.getBoundingClientRect().width>0&&parseFloat(getComputedStyle(e).fontSize)<16).length")
    page.evaluate(UPLOAD, [['Skript', base64.b64encode(_pdf('Skript', 2)).decode()]])
    page.evaluate("async()=>{view='skr';draw();await skOpen(S.scripts[0].id);await new Promise(r=>setTimeout(r,600))}")
    reader = page.evaluate("()=>{const e=new Event('gesturestart',{cancelable:true,bubbles:true});document.querySelector('#sv .svc').dispatchEvent(e);let a=[];for(let n=document.querySelector('#sv');n;n=n.parentElement)a.push(getComputedStyle(n).touchAction);return a.includes('pan-x pan-y')}")
    page.context.close()
    assert all(ta), f"touch-action ohne Zoomsperre: {ta}"
    assert gesture, "Safari-Zoomgeste nicht unterbunden"
    assert small == 0, f"{small} Eingabefelder unter 16 px (iOS zoomt beim Antippen)"
    assert not reader, "PDF-Reader würde Zoomsperre erben"


def check_qol_backup(browser, url):
    import base64
    b64 = lambda b: base64.b64encode(b).decode()
    ctx = browser.new_context(**IPAD, accept_downloads=True); page = ctx.new_page()
    page.goto(url); page.wait_for_timeout(800)
    page.evaluate(UPLOAD, [['Alpha', b64(_pdf('Alpha', 2))], ['Beta', b64(_pdf('Beta', 3))]])
    page.wait_for_timeout(300)
    due0 = page.evaluate("document.querySelector('#gear').dataset.backup||''")
    asked = page.evaluate("localStorage.getItem('rubrum.persistAsked')")
    # wie auf iOS: gespeicherte PDF von „Beta“ ist abgeschnitten (beginnt mit %PDF-, aber ohne %%EOF)
    page.evaluate("""async()=>{const b=S.scripts[1],r=await scriptRecord(b.id),u=new Uint8Array(await r.blob.arrayBuffer());window._beta=r.blob;
      await dbRun(dbName,'f','readwrite',st=>st.put({...r,blob:new Blob([u.slice(0,u.length>>1)],{type:'application/pdf'})},b.id))}""")
    page.evaluate("modal('bk')"); page.wait_for_timeout(300)
    with page.expect_download(): page.locator('#xa').click()
    page.wait_for_function("!/wird erstellt/.test(document.querySelector('#me').textContent)", timeout=15000)
    warn = page.evaluate("document.querySelector('#me').textContent")
    stamp1 = page.evaluate("localStorage.getItem('rubrum.lastFullExport')")
    page.evaluate("""async()=>{const b=S.scripts[1],r=await scriptRecord(b.id);await dbRun(dbName,'f','readwrite',st=>st.put({...r,blob:window._beta},b.id))}""")
    with page.expect_download() as dl: page.locator('#xa').click()
    page.wait_for_function("!/wird erstellt/.test(document.querySelector('#me').textContent)", timeout=15000)
    ok = page.evaluate("document.querySelector('#me').textContent")
    good = Path(os.environ.get("TMPDIR", "/tmp")) / "qol-gut.rubrum"; dl.value.save_as(str(good))
    age = page.evaluate("document.querySelector('#rb-backup-age')?.textContent||''")
    use = page.evaluate("document.querySelector('#rb-storage-use')?.textContent||''")
    due1 = page.evaluate("document.querySelector('#gear').dataset.backup||''")
    # Erinnerung nach 10 Tagen, abschaltbar, hält über Neuladen
    page.evaluate("localStorage.setItem('rubrum.lastFullExport',String(Date.now()-10*864e5))"); page.reload(); page.wait_for_timeout(900)
    due2 = page.evaluate("document.querySelector('#gear').dataset.backup||''")
    page.evaluate("modal('bk')"); page.locator('#rb-backup-age button').click(); page.reload(); page.wait_for_timeout(900)
    due3 = page.evaluate("document.querySelector('#gear').dataset.backup||''")
    # Ersetzen: Gegenüberstellung, Abbrechen ändert nichts, „Erst sichern, dann ersetzen“ sichert und ersetzt
    page.evaluate("S.scripts[0].name='Geändert';save()")
    page.evaluate("modal('bk')"); page.set_input_files('#xf', str(good)); page.locator('#xi').click()
    page.wait_for_selector('dialog.rb-replace[open]', timeout=8000)
    table = page.evaluate("[...document.querySelectorAll('dialog.rb-replace tr')].map(r=>r.textContent).join('|')")
    focus = page.evaluate("document.activeElement.textContent")
    page.locator('dialog.rb-replace button', has_text='Abbrechen').click(); page.wait_for_timeout(200)
    kept = page.evaluate("S.scripts[0].name")
    page.locator('#xi').click(); page.wait_for_selector('dialog.rb-replace[open]', timeout=8000)
    with page.expect_download() as dl2: page.locator('dialog.rb-replace .rb-safe').click()
    page.wait_for_function("S.scripts[0]?.name==='Alpha'", timeout=15000)
    backup = Path(os.environ.get("TMPDIR", "/tmp")) / "qol-vorher.rubrum"; dl2.value.save_as(str(backup))
    restored = page.evaluate(PAGES)
    ctx.close()
    assert due0 == 'due', f"Hinweispunkt ohne Backup fehlt: {due0!r}"
    assert asked in ('granted', 'denied'), f"Speicherschutz nicht angefragt: {asked}"
    assert 'Fehler' in warn and 'Beta' in warn and stamp1 is None, f"Prüfung erkennt unvollständige PDF nicht: {warn!r} {stamp1}"
    assert 'geprüft' in ok and '2 Skripte' in ok and '2 PDFs' in ok, f"Prüfmeldung: {ok!r}"
    assert 'heute' in age and due1 == '', f"Backup-Stand: {age!r} {due1!r}"
    assert 'belegt' in use, f"Speicherbelegung: {use!r}"
    assert due2 == 'due' and due3 == '', f"Erinnerung/Abschalten: {due2!r} {due3!r}"
    assert 'Skripte22' in table.replace(' ', '') and focus == 'Abbrechen', f"Gegenüberstellung: {table!r} Fokus {focus!r}"
    assert kept == 'Geändert', f"Abbrechen hat ersetzt: {kept}"
    assert backup.stat().st_size > 1000 and b'Ge\xc3\xa4ndert' in backup.read_bytes(), "Sicherung vor dem Ersetzen fehlt"
    assert [x[2] for x in restored] == [2, 3], f"Ersetzen nach Sicherung: {restored}"


def check_qol_script_undo(browser, url):
    import base64, hashlib
    b64 = lambda b: base64.b64encode(b).decode()
    # Wiederholen in der schwebenden Reader-Werkzeugleiste
    ctx = browser.new_context(viewport={"width": 1000, "height": 900}); page = ctx.new_page(); page.goto(url)
    page.evaluate("""async enc => { view='skr'; const b=Uint8Array.from(atob(enc),c=>c.charCodeAt(0));
        await skAdd([new File([b],'Folien.pdf',{type:'application/pdf'})]); await skOpen(S.scripts[0].id); }""", b64(_pdf('Folien', 2)))
    page.wait_for_selector(".pg .ink-overlay")
    page.locator('[title="Werkzeuge"]:visible').first.click(); page.locator('[title="Stift"]:visible').first.click()
    cdp = page.context.new_cdp_session(page)
    ev = lambda k, x, y: cdp.send("Input.dispatchMouseEvent", {"type": k, "pointerType": "pen", "x": x, "y": y, "button": "left", "buttons": int(k != "mouseReleased"), "force": .6})
    box = page.locator("#sv .pdf-surface").first.bounding_box(); x, y = box["x"] + 120, box["y"] + 160
    ev("mousePressed", x, y)
    for i in range(1, 16): ev("mouseMoved", x + 10 * i, y + 3 * i)
    ev("mouseReleased", x + 150, y + 45); page.wait_for_timeout(600)
    count = "() => document.querySelectorAll('#sv .svc .pg > .ink-overlay:not(.ink-live) path').length"
    dock = '#sv .ink-dock'
    if page.evaluate(f"document.querySelector('{dock}').classList.contains('folded')"): page.locator(f'{dock} .dock-fold').click(); page.wait_for_timeout(300)
    redo0 = page.evaluate(f"document.querySelector('{dock} [aria-label=Wiederholen]')?.disabled")
    drawn = page.evaluate(count)
    page.locator(f'{dock} [aria-label="Rückgängig"]').click(); page.wait_for_timeout(300); undone = page.evaluate(count)
    page.locator(f'{dock} [aria-label="Wiederholen"]').click(); page.wait_for_timeout(300); redone = page.evaluate(count)
    ctx.close()
    assert redo0 is True and drawn >= 1 and undone == 0 and redone == drawn, f"Wiederholen im Dock: {redo0} {drawn} {undone} {redone}"
    # Skript löschen → Rückgängig
    ctx = browser.new_context(**IPAD); page = ctx.new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(UPLOAD, [['Alpha', b64(_pdf('Alpha', 2))], ['Beta', b64(_pdf('Beta', 3))]])
    page.evaluate("""async()=>{const a=S.scripts[0];await dbRun(dbName,'f','readwrite',st=>st.put({pages:{1:[{t:'pen',c:'#000',w:2,p:[[1,1],[5,5]]}]}},inkKey(a.id)))}""")
    snap = """async()=>{const a=S.scripts.find(x=>x.name==='Alpha');if(!a)return null;const r=await scriptRecord(a.id);
      return [S.scripts.map(x=>x.name).join(),[...new Uint8Array(await crypto.subtle.digest('SHA-256',await r.blob.arrayBuffer()))].join(),JSON.stringify(await sdb('get',inkKey(a.id))),(a.bm||[]).join()]}"""
    page.evaluate("S.scripts[0].bm=[2];save()")
    before = page.evaluate(snap); alpha = page.evaluate("S.scripts[0].id"); beta = page.evaluate("S.scripts[1].id")
    page.evaluate("openView('skr')"); page.wait_for_timeout(300)
    page.locator('#m button[aria-label="Skript löschen: Alpha"]').click(); page.locator('dialog.rb-confirm[open] button.p').click()
    page.wait_for_selector('#ts button', timeout=4000); gone = page.evaluate("S.scripts.map(x=>x.name).join()")
    page.locator('#ts button', has_text='Rückgängig').click(); page.wait_for_function("S.scripts.length===2", timeout=4000)
    after = page.evaluate(snap)
    # ohne Rückgängig: nach 8 s endgültig weg
    page.locator('#m button[aria-label="Skript löschen: Alpha"]').click(); page.locator('dialog.rb-confirm[open] button.p').click()
    page.wait_for_timeout(500); still = page.evaluate(f"(async()=>!!(await sdb('get','{alpha}')))()")
    page.wait_for_timeout(8500); final = page.evaluate(f"(async()=>[!!(await sdb('get','{alpha}')),!!(await sdb('get',inkKey('{alpha}'))),localStorage.getItem('rubrum.pendingScriptDelete')])()")
    # Neuladen innerhalb der 8 s hinterlässt keine verwaiste PDF
    page.locator('#m button[aria-label="Skript löschen: Beta"]').click(); page.locator('dialog.rb-confirm[open] button.p').click()
    page.wait_for_timeout(300)
    page.reload(); page.wait_for_timeout(1500)
    orphan = page.evaluate(f"(async()=>[S.scripts.length,!!(await sdb('get','{beta}')),localStorage.getItem('rubrum.pendingScriptDelete')])()")
    ctx.close()
    assert gone == 'Beta', f"Löschen: {gone}"
    assert after == before, f"Rückgängig stellt nicht alles her: {before} → {after}"
    assert still is True and final == [False, False, None], f"Endgültiges Löschen: {still} {final}"
    assert orphan == [0, False, None], f"Verwaiste PDF nach Neuladen: {orphan}"


def check_qol_fast(browser, url):
    import base64
    b64 = lambda b: base64.b64encode(b).decode()
    setup = """()=>{const l=S.laws[0];S.marks[l.id]={[l.paras[1].key]:{star:true,hl:[],note:'Merke Kaufvertrag'},[l.paras[3].key]:{star:true,hl:[]}};save()}"""
    ctx = browser.new_context(**IPAD); page = ctx.new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LAW); page.evaluate(setup)
    page.evaluate(UPLOAD, [['Kaufrecht Skript', b64(_pdf('K', 2))]])
    for k in ('§ 3', '§ 2'): page.evaluate(f"go(S.laws[0].id,'{k}')"); page.wait_for_timeout(250)
    page.evaluate("openView('home')"); page.wait_for_timeout(300)
    page.locator('#q').focus(); page.wait_for_timeout(200)
    pop = page.evaluate("(()=>{const b=document.querySelector('#rb-recent');return b&&!b.hidden?[...b.querySelectorAll('.rb-recent-item strong')].map(x=>x.textContent):[]})()")
    page.keyboard.press('Escape'); page.evaluate("document.activeElement.blur();openView('home')"); page.wait_for_timeout(300)
    home = page.evaluate("[...document.querySelectorAll('#m .recent-work :is(a,button)')].map(x=>x.textContent)")
    page.locator('#q').fill('kauf'); page.wait_for_timeout(400)
    groups = page.evaluate("[...document.querySelectorAll('#m .rb-search-group > b')].map(x=>x.textContent)")
    page.locator('#q').fill(''); page.wait_for_timeout(1500)
    due = page.evaluate("[document.querySelector('#vl').dataset.due||'',document.querySelector('#vl').getAttribute('aria-label')||'']")
    # Timer-Ende
    title0 = page.evaluate("document.title")
    page.evaluate("S.timer={l:'Test',tid:'',block:'',mode:'p',acc:0,t0:Date.now()-60000,run:true,ph:'f',pe:Date.now()-1,rem:0,n:0};tmTick()")
    notice = page.evaluate("[!!document.querySelector('dialog.rb-timer-notice[open]'),document.title,S.timer.ph]")
    page.locator('dialog.rb-timer-notice button.p').click(); page.wait_for_timeout(200)
    title1 = page.evaluate("document.title"); page.evaluate("S.timer=null;save()")
    ctx.close()
    # iPhone-Lupe
    ctx = browser.new_context(**IPHONE); page = ctx.new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, LAW); page.evaluate(setup); page.evaluate("go(S.laws[0].id,'§ 4')"); page.wait_for_timeout(300)
    page.locator('#phone-search').click(); page.wait_for_timeout(300)
    phone = page.evaluate("[...document.querySelectorAll('dialog[open] .rb-recent-item strong')].map(x=>x.textContent)")
    page.locator('dialog[open] input[type=search]').fill('kauf'); page.wait_for_timeout(300)
    pgroups = page.evaluate("[...document.querySelectorAll('dialog[open] .rb-search-group > b')].map(x=>x.textContent)")
    page.locator('dialog[open] .rb-search-group button').first.click(); page.wait_for_timeout(400)
    went = page.evaluate("normFocus")
    ctx.close()
    assert pop[:2] == ['Testgesetz · § 2', 'Testgesetz · § 3'], f"Zuletzt geöffnet im Suchfeld: {pop}"
    assert len(home) == 3 and home[0] == 'Testgesetz · § 2', f"Weiterlesen: {home}"
    assert groups == ['In deinen Notizen · 1', 'Skripte · 1'], f"Suchgruppen: {groups}"
    assert due == ['2', 'Lernen · 2 Karten fällig'], f"Fällige Karten: {due}"
    assert notice[0] and notice[1].startswith('⏱') and notice[2] == 'b', f"Timer-Ende: {notice}"
    assert title1 == title0, f"Titel nicht zurückgesetzt: {title1!r}"
    assert phone and phone[0] == 'Testgesetz · § 4', f"iPhone zuletzt geöffnet: {phone}"
    assert pgroups == ['In deinen Notizen · 1'] and went == '§ 2', f"iPhone-Suche Notizen: {pgroups} {went}"


def check_qol_swipe(browser, url):
    long = "\n".join(f"§ {i} Norm {i}\n" + "\n".join(f"({j}) " + "Wer eine Sache verkauft, ist verpflichtet, sie zu übergeben. " * 6 for j in range(1, 9)) for i in range(1, 6))
    ctx = browser.new_context(**IPHONE); page = ctx.new_page(); page.goto(url); page.wait_for_timeout(800)
    page.evaluate(ADD_LAW, long); page.evaluate("go(S.laws[0].id,'§ 2')"); page.wait_for_timeout(400)
    cdp = page.context.new_cdp_session(page)
    def swipe(dx, dy, steps=8):
        box = page.locator('#m .txt').first.bounding_box(); x0, y0 = box['x'] + box['width'] / 2, min(box['y'] + 200, 600)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x0, 'y': y0}]})
        for i in range(1, steps + 1):
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x0 + dx * i / steps, 'y': y0 + dy * i / steps}]}); page.wait_for_timeout(16)
        cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []}); page.wait_for_timeout(500)
        return page.evaluate("normFocus")
    left = swipe(-200, 10)
    right = swipe(200, -10)
    y0 = page.evaluate("scrollY"); vert = swipe(0, -320); scrolled = page.evaluate("scrollY") - y0
    diag = swipe(-150, -150)
    short = swipe(-40, 0)
    page.evaluate("document.querySelector('#m').classList.add('law-drawing')"); pencil = swipe(-200, 0)
    ctx.close()
    assert left == '§ 3' and right == '§ 2', f"Wischen: {left} {right}"
    assert vert == '§ 2' and scrolled > 50, f"Senkrecht scrollt nicht oder wechselt: {vert} {scrolled}"
    assert diag == '§ 2' and short == '§ 2' and pencil == '§ 2', f"Ungewollter Wechsel: {diag} {short} {pencil}"


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    handler = partial(SimpleHTTPRequestHandler, directory=root)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"))
            url = f"http://127.0.0.1:{server.server_port}/"
            results = []
            for name, fn in (("Keine Filter-Ansammlung", check_no_filter_growth),
                             ("Kontrast Markenzusatz", check_brand_contrast),
                             ("Reader ohne Glas", check_reader_without_glass),
                             ("WebKit: Blöcke ohne Hintergrundfilter", check_webkit_blocks_without_backdrop),
                             ("Normwechsel hält Position", check_norm_switch_keeps_position),
                             ("Import älterer Sicherungen", check_legacy_import),
                             ("Speichern nach dem Bild", check_save_after_paint),
                             ("Suchindex im Leerlauf", check_search_warm),
                             ("Scrollen ohne Blockfilter", check_scroll_calm),
                             ("Auswahllisten mit Namen", check_select_names),
                             ("Bereichswechsel ohne Zwangslayout", check_view_switch_no_forced_layout),
                             ("UX: Navigation und iPhone-Suche", check_ux_navigation),
                             ("UX: Lernplan-Start und Lernen-Abschnitte", check_ux_plan_and_learn),
                             ("UX: App-Dialoge und Rückgängig", check_ux_dialogs_undo),
                             ("UX: Tippziele und Dateiknopf", check_ux_targets_and_file),
                             ("UX: Tastenkürzel", check_ux_shortcuts),
                             ("Mehrere PDFs: Upload, Prüfen, Ersetzen", check_pdf_upload_and_replace),
                             ("Vollexport mit falschen PDF-Längen", check_broken_rubrum_recovery),
                             ("Pencil, dann Finger-Scroll (iPad)", check_pencil_then_finger_scroll),
                             ("Reader: Lupe sucht im offenen Gesetz", check_reader_split_search_scope),
                             ("Kein Seiten-Zoom in der Oberfläche", check_no_page_zoom),
                             ("Komfort: Backup prüfen, erinnern, sicher ersetzen", check_qol_backup),
                             ("Komfort: Skript löschen rückgängig, Wiederholen im Dock", check_qol_script_undo),
                             ("Komfort: Zuletzt geöffnet, Timer-Ende, fällige Karten, Suche", check_qol_fast),
                             ("Komfort: Wischen zwischen Normen", check_qol_swipe)):
                try: fn(browser, url); results.append(f"OK    {name}")
                except Exception as e: results.append(f"FEHLER {name}: {str(e).splitlines()[0][:160]}")
            browser.close()
        server.shutdown()
    print("\n".join(results))
    raise SystemExit(any(r.startswith("FEHLER") for r in results))
