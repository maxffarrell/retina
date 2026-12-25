// Deja un corto de Retina abierto, con la escena cargada en la gráfica, y le manda órdenes sueltas.
//
//   node herramientas/retina.mjs abre vela                  carga la escena y se queda esperando
//   node herramientas/retina.mjs lista                      nombres de piezas y materiales
//   node herramientas/retina.mjs mira material=vidrio
//   node herramientas/retina.mjs imagen n=30 objeto=frasco sale=a.png calidad=boceto
//   node herramientas/retina.mjs tira n=30 cuantos=5 objeto=frasco sale=t.png     cuánto tiembla
//   node herramientas/retina.mjs cambia material.vidrio.rugosidad=0.1 camara.fov=20
//   node herramientas/retina.mjs deshaz
//   node herramientas/retina.mjs cierra
//
// También en inglés, con la respuesta en inglés: open, list, look, set, undo, render, strip, close (herramientas/ingles.mjs).
//
// Contesta siempre una línea de JSON y sale con 0 si ha ido bien. También admite la orden entera en JSON. Las órdenes están
// en src/motor/abierto.blood. Con varias escenas abiertas, `sesion=nombre` elige. Se cierra sola tras 10 minutos sin uso.
// Cada escena abierta ocupa memoria de la gráfica (1 GB la vela, más de 3 el camaleón) y, si se llena, todo va diez veces
// más lento: cierra las que no uses.
//
//   abre <corto> [ancho=1920] [sesion=...] [en=carpeta] [exe=ruta]   `en` es la carpeta que tiene `shaders`; por defecto, el proyecto
import { spawn } from 'node:child_process'
import { createServer, connect } from 'node:net'
import { existsSync, mkdirSync, openSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createInterface } from 'node:readline'
import { camino_es, es_ingles, orden_es, respuesta_en, valor_es } from './ingles.mjs'

const raiz = resolve(dirname(fileURLToPath(import.meta.url)), '..'), sitio = join(raiz, 'salida', 'abiertos'), OCIO = 10 * 60e3
const ficha = s => join(sitio, `${s}.json`), acaba = (o, c = o.ok ? 0 : 1) => { if (ingles) o = respuesta_en(typeof o === 'string' ? JSON.parse(o) : o); console.log(typeof o === 'string' ? o : JSON.stringify(o)); process.exit(c) }
// Lo mismo que `entorno.ps1`: una rama de trabajo usa las herramientas del Retina que la contiene, y el turno de gráfica del de más afuera
const sube = d => existsSync(join(d, '.tools', 'blood')) ? d : dirname(d) === d ? raiz : sube(dirname(d)), comun = sube(raiz)
const fuera = (d, u) => { if (existsSync(join(d, '.tools', 'blood'))) u = d; return dirname(d) === d ? u : fuera(dirname(d), u) }, turno = fuera(comun, comun)
let ingles = false   // la orden ha llegado en inglés: se contesta igual
const tubo = s => process.platform === 'win32' ? `\\\\.\\pipe\\retina-${s}` : join(sitio, `${s}.sock`)
// Lo mismo que en gpu.ps1: el archivo lleva desde qué hora no se puede usar esta gráfica
const ocupado = () => { const f = join(turno, 'salida', 'pc_ocupado.txt'); return existsSync(f) && Date.now() >= new Date(readFileSync(f, 'utf8').split('\n')[0].trim()).getTime() }
const valor = v => { try { return JSON.parse(v) } catch { return v } }

// Las bibliotecas viven en .tools
function entorno() {
  const e = { ...process.env, RETINA_TURNO: process.env.RETINA_TURNO ?? join(turno, 'salida', 'gpu.turno') }, t = join(comun, '.tools')
  if (process.platform === 'win32') { const k = Object.keys(e).find(k => k.toUpperCase() === 'PATH') ?? 'PATH'; e[k] = `${join(t, 'oidn', 'bin')};${e[k]}`; e.VK_LAYER_PATH = join(t, 'vksdk', 'Bin') }
  return e
}

function pide(sesion, linea) {
  return new Promise((bien, mal) => {
    const c = connect(tubo(sesion)); let t = ''
    c.on('error', mal); c.on('data', d => { t += d }); c.on('end', () => bien(t.trim())); c.write(linea + '\n')
  })
}

function sirve([sesion, carpeta, exe, ...args]) {
  const motor = spawn(exe, args, { cwd: carpeta, env: entorno(), stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true })
  const espera = []; let listo = null, reloj
  const fin = c => { rmSync(ficha(sesion), { force: true }); if (process.platform !== 'win32') rmSync(tubo(sesion), { force: true }); process.exit(c) }
  const vive = () => { clearTimeout(reloj); reloj = setTimeout(() => motor.stdin.end('{"orden":"sal"}\n'), OCIO) }
  createInterface({ input: motor.stdout }).on('line', l => {
    if (!listo) { listo = l; writeFileSync(ficha(sesion), JSON.stringify({ sesion, pid: process.pid, motor: motor.pid, carpeta, exe, listo: JSON.parse(l) })); return }
    espera.shift()?.end(l + '\n'); vive()
  })
  motor.on('error', e => { console.error(String(e)); fin(1) })
  motor.on('exit', c => { for (const s of espera) s.end(JSON.stringify({ ok: false, error: `el motor se ha cerrado (${c})` }) + '\n'); setTimeout(() => fin(c ?? 1), 100) })
  createServer({ allowHalfOpen: true }, s => {
    s.on('error', () => {})
    createInterface({ input: s }).once('line', l => {
      if (l === 'cierra') { motor.stdin.end('{"orden":"sal"}\n'); s.end('{"ok":true}\n'); return }
      espera.push(s); motor.stdin.write(l + '\n'); vive()
    })
  }).listen(tubo(sesion))
  vive()
}

const abiertas = () => existsSync(sitio) ? readdirSync(sitio).filter(f => f.endsWith('.json')).map(f => f.slice(0, -5)) : []

async function manda() {
  let [orden, ...resto] = process.argv.slice(2)
  if (es_ingles(orden)) { ingles = true; orden = orden_es(orden) }
  if (!orden) acaba({ ok: false, error: 'falta la orden: abre, abiertas, lista, mira, cambia, deshaz, imagen, tira, guarda, recupera, cierra' })
  if (orden === '_sirve') return sirve(resto)
  if (orden === 'abiertas') acaba({ ok: true, abiertas: abiertas().map(s => JSON.parse(readFileSync(ficha(s)))) })
  let o = orden.startsWith('{') ? JSON.parse(orden) : { orden }, sesion, sueltos = []
  for (const a of resto) {
    const i = a.indexOf('='); if (i < 0) { sueltos.push(a); continue }
    const camino = a.slice(0, i).split('.').map(t => ingles ? camino_es(t) : t), ultimo = camino.pop(); let en = o
    for (const c of camino) en = en[c] ??= {}
    en[ultimo] = ingles ? valor_es(ultimo, valor(a.slice(i + 1))) : valor(a.slice(i + 1))
  }
  sesion = o.sesion; delete o.sesion
  if (['abre', 'imagen', 'tira', 'guarda', 'recupera'].includes(o.orden) && ocupado()) acaba({ ok: false, error: 'Alguien está usando la gráfica de este PC (salida/pc_ocupado.txt): hazlo en Colab, herramientas/colab/LEEME.md' })
  if (o.orden === 'abre') {
    const corto = sueltos[0]; if (!corto) acaba({ ok: false, error: 'di qué corto: abre vela' })
    sesion ??= corto; if (!/^[\w-]+$/.test(sesion)) acaba({ ok: false, error: 'el nombre de la sesión solo lleva letras, números y guiones' })
    if (existsSync(ficha(sesion))) { try { await pide(sesion, '{"orden":"mira"}'); acaba({ ...JSON.parse(readFileSync(ficha(sesion))).listo, ya_estaba: true }) } catch { rmSync(ficha(sesion), { force: true }) } }
    const carpeta = resolve(o.en ?? raiz), exe = resolve(o.exe ?? join(carpeta, 'salida', `cortos.${corto}${process.platform === 'win32' ? '.exe' : ''}`))
    if (!existsSync(exe)) acaba({ ok: false, error: `no está ${exe}: compílalo con ./c.ps1 cortos.${corto}.main` })
    // Sin la carpeta del turno, el motor esperaría media hora a que la gráfica quedara libre
    mkdirSync(join(turno, 'salida'), { recursive: true }); mkdirSync(sitio, { recursive: true }); const diario = join(sitio, `${sesion}.log`), f = openSync(diario, 'w')
    const p = spawn(process.execPath, [fileURLToPath(import.meta.url), '_sirve', sesion, carpeta, exe, 'abierta', ...(o.ancho ? [String(o.ancho)] : []), ...sueltos.slice(1)], { detached: true, stdio: ['ignore', f, f], windowsHide: true })
    let muerto = false; p.on('exit', () => { muerto = true }); p.unref()
    while (!existsSync(ficha(sesion)) && !muerto) await new Promise(r => setTimeout(r, 50))
    const otras = abiertas().filter(s => s !== sesion)
    acaba(muerto ? { ok: false, error: readFileSync(diario, 'utf8').trim() || 'el motor no ha arrancado' } : { ...JSON.parse(readFileSync(ficha(sesion))).listo, ...(otras.length ? { abiertas_ademas: otras } : {}) })
  }
  if (!sesion) { const v = abiertas(); if (v.length !== 1) acaba({ ok: false, error: v.length ? `hay varias abiertas, elige con sesion=: ${v.join(', ')}` : 'no hay nada abierto: node herramientas/retina.mjs abre vela' }); sesion = v[0] }
  for (const k of ['sale', 'de']) if (o[k]) o[k] = resolve(o[k])
  try { const r = await pide(sesion, o.orden === 'cierra' ? 'cierra' : JSON.stringify(o)); acaba(r, JSON.parse(r).ok ? 0 : 1) }
  catch (e) { acaba({ ok: false, error: `la sesión «${sesion}» no contesta (${e.code ?? e})` }) }
}
manda()
