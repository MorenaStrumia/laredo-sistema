#!/usr/bin/env python3
"""Agente de testing — Sistema La Redo (ventas, stock, costos y contable).

Abre index.html en un navegador de prueba con Firebase SIMULADO (tests/simulador/firebase-compat.js):
nunca toca la base real ni sale a internet. Recorre todos los módulos y pestañas, abre cada
ventana (jornada, movimiento, cobro, equipos, gestión, resguardo…) y anota excepciones y errores.

Uso:  python3 tests/e2e/agente.py
Informe en tests/e2e/salida/informe.md (y capturas). Sale con código 1 si algo falla.
"""
import functools, http.server, json, os, re, socketserver, sys, threading, time, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
PUBLIC, SIMUL, SALIDA = RAIZ, RAIZ / "tests" / "simulador", RAIZ / "tests" / "e2e" / "salida"
SALIDA.mkdir(parents=True, exist_ok=True)
MODULOS = ["ventas", "stock", "historial", "costos", "contable"]
VENTANAS = ["abrirNuevaJornada", "abrirJornadaNueva", "abrirMovimiento", "abrirEquipos", "abrirGestion", "abrirGestionStock",
            "abrirModalNuevoItemStock", "abrirResumen", "abrirBackup", "abrirCierreCaja", "abrirCobro"]

class Silencioso(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

def servir():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Silencioso, directory=str(PUBLIC)))
    srv.daemon_threads = True; threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/index.html"

RES, PRUEBAS = [], []
class Fallo(Exception): pass
def esperar(cond, msg):
    if not cond: raise Fallo(msg)

class Sesion:
    def __init__(self, nav, url, ancho=1280):
        self.errores, self.salidas, self.dialogos = [], [], []
        self.ctx = nav.new_context(viewport={"width": ancho, "height": 900}, locale="es-AR", timezone_id="America/Argentina/Buenos_Aires")
        self.ctx.add_init_script("window.__SIM = {docs:{}, escrituras:[]};")
        self.ctx.route("**/*", self._ruta)
        self.pg = self.ctx.new_page()
        self.pg.on("pageerror", lambda e: self.errores.append(f"Excepción: {e}"))
        self.pg.on("console", lambda m: self.errores.append(f"Consola: {m.text[:200]}") if m.type == "error" and "Failed to load" not in m.text and "ERR_" not in m.text else None)
        self.pg.on("dialog", lambda dl: (self.dialogos.append(dl.message), dl.dismiss() if dl.type in ("confirm", "prompt") else dl.accept()))
        self.pg.goto(url); self.pg.wait_for_timeout(1500)

    def _ruta(self, route):
        u = route.request.url
        if "gstatic.com/firebasejs/" in u:
            body = (SIMUL / "firebase-compat.js").read_text(encoding="utf-8") if "app-compat" in u else "/* simulado */"
            return route.fulfill(status=200, content_type="application/javascript", body=body)
        if u.startswith("http://127.0.0.1") or u.startswith("data:"): return route.continue_()
        if any(x in u for x in ("firestore.googleapis", "identitytoolkit", "securetoken", "firebaseio")): self.salidas.append(u)
        return route.abort()

    def nuevos(self, antes): return self.errores[antes:]
    def cerrar_ventanas(self):
        self.pg.evaluate("() => document.querySelectorAll('[id^=\"modal-\"]').forEach(m => { try { cerrarModal(m.id) } catch (e) {} })"); self.pg.wait_for_timeout(150)
    def cerrar(self): self.ctx.close()

def prueba(nombre, ancho=1280):
    def deco(fn):
        def corre(nav, url):
            s = Sesion(nav, url, ancho); t0 = time.time()
            try:
                esperar(s.pg.evaluate("typeof cambiarModulo === 'function'"), "La app no terminó de cargar.")
                fn(s)
                esperar(not s.errores, "Errores en la página: " + " | ".join(s.errores[:5]))
                esperar(not s.salidas, "La app intentó conectarse a Firebase real: " + ", ".join(s.salidas[:3]))
                RES.append((nombre, True, "", time.time() - t0))
            except Exception as e:
                cap = SALIDA / (re.sub(r"\W+", "_", nombre)[:50] + ".png")
                try: s.pg.screenshot(path=str(cap), full_page=True)
                except Exception: cap = None
                det = str(e) if isinstance(e, Fallo) else "".join(traceback.format_exception_only(type(e), e)).strip()
                RES.append((nombre, False, det + (f" (captura: {cap.name})" if cap else ""), time.time() - t0))
            finally:
                s.cerrar()
        PRUEBAS.append(corre); return corre
    return deco

@prueba("Arranque en celular sin errores", ancho=400)
def _(s):
    s.pg.screenshot(path=str(SALIDA / "inicio_celular.png"))

@prueba("Recorre todos los módulos y pestañas")
def _(s):
    for m in MODULOS:
        antes = len(s.errores); s.pg.evaluate("m => cambiarModulo(m)", m); s.pg.wait_for_timeout(500)
        esperar(not s.nuevos(antes), f"Error al abrir «{m}»: " + " | ".join(s.nuevos(antes)[:3]))
        s.pg.screenshot(path=str(SALIDA / f"modulo_{m}.png"))
    s.pg.evaluate("cambiarModulo('stock')")
    for modo in ("carga", "historial"):
        antes = len(s.errores); s.pg.evaluate("m => stockCambiarModo(m)", modo); s.pg.wait_for_timeout(400)
        esperar(not s.nuevos(antes), f"Error en Stock → «{modo}»: " + " | ".join(s.nuevos(antes)[:3]))

@prueba("Abre y cierra cada ventana (jornada, movimiento, cobro, equipos…)")
def _(s):
    probadas = 0
    for m in MODULOS:
        s.pg.evaluate("m => cambiarModulo(m)", m); s.pg.wait_for_timeout(200)
        for v in VENTANAS:
            if not s.pg.evaluate(f"typeof {v} === 'function'"): continue
            antes = len(s.errores); s.pg.evaluate(f"() => {v}()"); s.pg.wait_for_timeout(300); probadas += 1
            esperar(not s.nuevos(antes), f"Error en «{v}» (módulo {m}): " + " | ".join(s.nuevos(antes)[:3]))
            s.cerrar_ventanas()
    esperar(probadas >= 8, f"Solo se pudieron probar {probadas} ventanas.")

@prueba("Abrir caja: crea la jornada en la base")
def _(s):
    s.pg.evaluate("cambiarModulo('ventas')"); s.pg.evaluate("abrirNuevaJornada()"); s.pg.wait_for_timeout(300)
    s.pg.fill("#j-fecha", "2026-12-20"); s.pg.fill("#j-desc", "Jornada del agente de testing")
    s.pg.click("#modal-nueva-jornada .btn-confirmar"); s.pg.wait_for_timeout(800)
    w = s.pg.evaluate("window.__SIM.escrituras")
    esperar([x for x in w if "Jornada del agente de testing" in json.dumps(x.get("data") or {}, ensure_ascii=False)], "Al abrir la caja no se guardó la jornada.")
    esperar(not s.dialogos or all("error" not in d.lower() for d in s.dialogos), "Aviso de error al abrir la caja: " + " | ".join(s.dialogos))
    s.pg.screenshot(path=str(SALIDA / "jornada_abierta.png"))

@prueba("Contraseñas: Morena la crea al primer ingreso y después la pide")
def _(s):
    s.pg.evaluate("logout()"); s.pg.click(".user-btn.morena"); s.pg.wait_for_selector("#modal-clave.visible")
    esperar("Creá tu contraseña" in s.pg.inner_text("#clave-titulo"), "En el primer ingreso no pide crear la contraseña.")
    s.pg.fill("#clave-1", "redo2027"); s.pg.fill("#clave-2", "otra"); s.pg.click("#clave-ok"); s.pg.wait_for_timeout(300)
    esperar("no coinciden" in s.pg.inner_text("#clave-error"), "Acepta dos contraseñas distintas.")
    s.pg.fill("#clave-2", "redo2027"); s.pg.click("#clave-ok"); s.pg.wait_for_timeout(1200)
    esperar(s.pg.is_visible("#caja-selector"), "Después de crear la contraseña no pasa a elegir la caja.")
    guardado = json.dumps(s.pg.evaluate("window.__SIM.docs"), ensure_ascii=False)
    esperar("redo2027" not in guardado and '"hash"' in guardado, "La contraseña quedó guardada sin cifrar.")
    # segundo ingreso: la pide
    s.pg.evaluate("document.getElementById('caja-selector').style.display='none'"); s.pg.click(".user-btn.morena"); s.pg.wait_for_selector("#modal-clave.visible")
    esperar("Contraseña de Morena" in s.pg.inner_text("#clave-titulo"), "En el segundo ingreso no pide la contraseña.")
    s.pg.fill("#clave-1", "mal"); s.pg.click("#clave-ok"); s.pg.wait_for_timeout(1000)
    esperar("incorrecta" in s.pg.inner_text("#clave-error") and not s.pg.is_visible("#caja-selector"), "Con contraseña incorrecta deja entrar.")
    s.pg.fill("#clave-1", "redo2027"); s.pg.click("#clave-ok"); s.pg.wait_for_timeout(1000)
    esperar(s.pg.is_visible("#caja-selector"), "Con la contraseña correcta no deja entrar.")
    s.pg.click(".caja-btn >> nth=0"); s.pg.wait_for_timeout(600)
    esperar(s.pg.is_visible("#btn-claves"), "Morena no ve el botón de contraseñas.")
    # blanquear a Mariano
    s.pg.evaluate("window.confirm = () => true"); s.pg.click("#btn-claves"); s.pg.click("#btn-blanquear-mariano"); s.pg.wait_for_timeout(500)
    claves = s.pg.evaluate("Object.entries(window.__SIM.docs).find(([k]) => k.endsWith('laredo_config/claves'))")
    esperar(claves and "Mariano" in claves[1] and claves[1]["Mariano"] is None, f"No se blanqueó la contraseña de Mariano: {claves}")
    s.pg.screenshot(path=str(SALIDA / "claves_morena.png"))

@prueba("Cajera: sin contraseña, solo Ventas y la jornada abierta")
def _(s):
    s.pg.evaluate("logout()"); s.pg.click(".user-btn.cajera"); s.pg.wait_for_timeout(300)
    esperar(not s.pg.is_visible("#modal-clave") and s.pg.is_visible("#caja-selector"), "A la Cajera le pide contraseña.")
    s.pg.click(".caja-btn >> nth=0"); s.pg.wait_for_timeout(600)
    vis = {t: s.pg.is_visible("#tab-" + t) for t in ("ventas", "contable", "historial", "stock", "costos")}
    esperar(vis == {"ventas": True, "contable": True, "historial": False, "stock": False, "costos": False}, f"Pestañas que ve la Cajera: {vis}")
    s.pg.click("#tab-contable"); s.pg.wait_for_timeout(400)
    esperar(not s.pg.is_visible("#screen-contable .cont-sidebar"), "La Cajera ve la lista de jornadas (cerradas incluidas).")
    # el detalle ocupa todo el ancho (no queda en la columna angosta de la lista)
    s.pg.evaluate("verJornada && (jornadaActiva = {id:'j1', estado:'abierta', fechaDisplay:'jue, 31 dic 2026', creadoPor:'Morena', _movimientos:[]}, renderJornadaDetalle(jornadaActiva))"); s.pg.wait_for_timeout(300)
    ancho = s.pg.evaluate("document.getElementById('cont-main').getBoundingClientRect().width")
    esperar(ancho > 1000, f"El detalle de la jornada de la Cajera queda angosto ({ancho:.0f} px).")
    esperar(not s.pg.is_visible("#btn-claves") and not s.pg.is_visible("#btn-mov"), "La Cajera ve botones de administración o de movimientos.")
    s.pg.screenshot(path=str(SALIDA / "cajera_contable.png"))

def main():
    srv, url = servir()
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for corre in PRUEBAS: corre(nav, url)
        nav.close()
    srv.shutdown()
    ok = sum(1 for r in RES if r[1])
    lineas = ["# Agente de testing — Sistema La Redo", "", f"**{ok} de {len(RES)} pruebas bien.** Firebase simulado: no se tocó la base real.", "",
              "| Resultado | Prueba | Detalle |", "|---|---|---|"]
    lineas += [f"| {'✅' if b else '❌'} | {n} | {dd.replace('|', '/') if dd else f'{t:.1f} s'} |" for n, b, dd, t in RES]
    inf = "\n".join(lineas) + "\n"
    (SALIDA / "informe.md").write_text(inf, encoding="utf-8"); print(inf)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f: f.write(inf)
    sys.exit(0 if ok == len(RES) else 1)

if __name__ == "__main__":
    main()
