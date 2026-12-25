# Banco de pruebas: enfrenta ramas del motor en los siete planos de Feria y dice si entran o no.
#
#   python benchmark/banco.py prueba <rama> [<rama>…] [contra=base] [semillas=3] [modo=chispa|tiembla] [cristal=8] [muestras=2] [umbral=0] [ancho=1920]
#   python benchmark/banco.py referencia [semillas=4] [pausa=0]     la imagen buena de cada plano, con la rama `base` (una vez por versión de Feria; si se corta,
#                                             sigue donde estaba; `pausa` deja segundos libres a los demás entre planos)
#   python benchmark/banco.py compila <rama>              solo compila lo que haya cambiado
#   python benchmark/banco.py perfil <rama>               en qué se va cada fotograma, por etapas
#   python benchmark/banco.py historia                    todas las pruebas hechas, con su veredicto
#
# Una rama es una carpeta de salida/dev. `rama:cristal=3,muestras=2` la prueba con otros ajustes; `contra` admite lo mismo.
# Las ramas corren alternadas, con el turno de la gráfica cogido por pasada, y cada semilla repite los planos con otros números al azar:
# así se sabe cuánto de la diferencia es ruido. «chispa» mide tiempo y error de un fotograma limpio y del mismo sin limpiar;
# «tiembla», cinco seguidos con los vecinos juntados (tiempo, error y temblor): es la que decide antes de integrar.
#
# ENTRA solo si en los siete planos no tarda más ni tiene más error (ni temblor), quitando el ruido de la medida, y gana algo.
import ctypes, hashlib, json, math, os, shutil, statistics as st, subprocess, sys, time
import numpy as np
from PIL import Image

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = AQUI
while not os.path.isdir(os.path.join(RAIZ, '.tools', 'blood')):
    RAIZ, antes = os.path.dirname(RAIZ), RAIZ
    if RAIZ == antes:
        sys.exit('No encuentro la carpeta de Retina (.tools/blood)')
# La gráfica es una sola: el turno, y las ramas, son los del Retina de más afuera
FUERA = d = RAIZ
while d != os.path.dirname(d):
    d = os.path.dirname(d)
    if os.path.isdir(os.path.join(d, '.tools', 'blood')):
        FUERA = d
DEV = os.path.join(FUERA, 'salida', 'dev')
FOTOS = os.path.join(DEV, 'banco')
WIN = os.name == 'nt'
if WIN:
    os.environ['PATH'] = ';'.join(os.path.join(RAIZ, '.tools', x, 'bin') for x in ('blood', 'llvm', 'vksdk', 'oidn')) + ';' + os.environ['PATH']
PLANOS = [('ojos', 0, 41), ('cristal', 42, 77), ('pelo', 78, 113), ('piel', 114, 149), ('texturas', 150, 185), ('humo', 186, 221), ('todo', 222, 287)]
CENTRO = {p: (a + b) // 2 for p, a, b in PLANOS}
AJUSTES = {'ancho': 1920, 'instantes': 16, 'muestras': 2, 'cristal': 8, 'umbral': 0}
MARGEN = 1.0   # % que se perdona siempre, además del ruido


class Turno:
    """El mismo cerrojo que gpu.ps1: nadie más usa la gráfica mientras se mide."""
    def __enter__(self):
        self.h = None
        if not WIN:
            return self
        f = os.path.join(FUERA, 'salida', 'gpu.turno')
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.CreateFileW.restype = ctypes.c_void_p
        t = time.time()
        # Por orden de llegada: cada uno deja su papeleta, que Windows borra sola si el programa muere
        cola = os.path.join(FUERA, 'salida', 'gpu.cola')
        os.makedirs(cola, exist_ok=True)
        yo = f'{time.time_ns() // 1000000:015d}_{os.getpid()}'
        papeleta = os.open(os.path.join(cola, yo), os.O_CREAT | os.O_RDWR | os.O_TEMPORARY)
        while True:
            if os.path.exists(os.path.join(FUERA, 'salida', 'pc_ocupado.txt')):
                sys.exit('Alguien está usando la gráfica (salida/pc_ocupado.txt): hazlo en Colab')
            h = k.CreateFileW(f, 0xC0000000, 0, None, 4, 0x80, None) if min(os.listdir(cola), default=yo) >= yo else None
            if h not in (None, ctypes.c_void_p(-1).value):
                self.h, self.k = h, k
                os.close(papeleta)
                return self
            if time.time() - t > 3600:
                sys.exit('La gráfica lleva una hora ocupada')
            time.sleep(.15)

    def __exit__(self, *_):
        if self.h:
            self.k.CloseHandle(ctypes.c_void_p(self.h))
            time.sleep(.4)   # deja pasar a quien estuviera esperando


def carpeta(rama):
    c = os.path.join(DEV, rama)
    return c if os.path.isdir(os.path.join(c, 'src')) else sys.exit(f'No existe la rama {rama} en {DEV}')


def huella(c, partes, extra=()):
    h = hashlib.sha1()
    # Las opciones de compilación cambian el SPIR-V aunque el GLSL sea idéntico.
    # Cuenta tanto para la copia congelada como para la marca de los shaders.
    if 'shaders' in partes:
        with open(os.path.join(c, 'shaders.ps1'), 'rb') as script:
            h.update(script.read())
    for p in partes:
        for d, _, fs in sorted(os.walk(os.path.join(c, p))):
            for f in sorted(fs):
                if f.endswith(('.blood', '.comp', '.glsl', '.lock')):
                    h.update(f.encode()); h.update(open(os.path.join(d, f), 'rb').read())
    return h.hexdigest()[:12]


class Solo:
    """Que dos bancos a la vez no compilen la misma rama. El archivo se borra solo si el programa muere."""
    def __init__(self, f):
        self.f = f

    def __enter__(self):
        while True:
            try:
                self.h = os.open(self.f, os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, 'O_TEMPORARY', 0))
                return
            except OSError:
                time.sleep(.3)

    def __exit__(self, *_):
        os.close(self.h)


def compila(rama):
    """Deja la versión compilada en banco/programas/<rama>_<huella> y devuelve esa carpeta. Ahí no se vuelve a tocar: así se puede
    seguir trabajando en la rama, o juntar cosas en `base`, con pruebas en marcha."""
    c = carpeta(rama)
    os.makedirs(os.path.join(c, 'salida'), exist_ok=True)
    os.makedirs(os.path.join(FOTOS, 'programas'), exist_ok=True)
    with Solo(os.path.join(c, 'salida', 'compila.turno')):
        d = os.path.join(FOTOS, 'programas', f'{rama}_{huella(c, ["src", "shaders"])}')
        if os.path.isdir(d):
            return d
        for nombre, partes, orden, prueba in (('shaders', ['shaders'], ['shaders.ps1'], 'shaders/trazador.spv'), ('programa', ['src'], ['c.ps1', 'cortos.feria.main', 'feria_banco'], 'salida/feria_banco.exe')):
            marca, h = os.path.join(c, 'salida', f'huella_{nombre}.txt'), huella(c, partes)
            if os.path.exists(marca) and open(marca).read() == h and os.path.exists(os.path.join(c, prueba)):
                continue
            t = time.time()
            p = subprocess.run(['pwsh', '-NoProfile', '-File', os.path.join(c, orden[0]), *orden[1:]], cwd=c, capture_output=True, text=True, encoding='utf8', errors='replace')
            if p.returncode:
                sys.exit(f'{rama}: no compila ({nombre})\n{(p.stdout + p.stderr)[-3000:]}')
            open(marca, 'w').write(h)
            print(f'{rama}: {nombre} en {time.time() - t:.0f} s', flush=True)
        tmp = d + '.tmp'
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, 'salida'))
        os.makedirs(os.path.join(tmp, 'shaders'))
        shutil.copy2(os.path.join(c, 'salida', 'feria_banco.exe'), os.path.join(tmp, 'salida', 'cortos.feria.exe'))
        for f in os.listdir(os.path.join(c, 'shaders')):
            if f.endswith('.spv'):
                shutil.copy2(os.path.join(c, 'shaders', f), os.path.join(tmp, 'shaders', f))
        os.rename(tmp, d)
        return d


def pasada(prog, o, semilla, tramos, destino, vecinos=0, crudo=False):
    c = prog
    os.makedirs(destino, exist_ok=True)
    orden = [os.path.join(c, 'salida', 'cortos.feria' + ('.exe' if WIN else '')), tramos, str(o['ancho']), str(o['instantes']), str(o['muestras']), destino, str(vecinos), str(o['cristal'])] + ([str(o['umbral'])] if o['umbral'] else [])
    env = {**os.environ, 'FERIA_SEMILLA': str(semilla), **({'FERIA_CRUDO': '1'} if crudo else {}), **o.get('env', {})}
    with Turno():
        p = subprocess.run(orden, cwd=c, capture_output=True, text=True, encoding='utf8', errors='replace', env=env)
    if p.returncode:
        sys.exit(f'{os.path.basename(prog)} ha fallado ({p.returncode}): {p.stderr.strip()[-600:]}')
    f = [json.loads(x) for x in p.stdout.splitlines() if x.startswith('{')]
    return f[0], f[1:]


def foto(d, n):
    return np.asarray(Image.open(os.path.join(d, f'{10000 + n}.png')).convert('RGB')).astype(np.float32)


def peso(c):
    s = os.path.join(c, 'shaders')
    fs = [os.path.join(c, 'salida', 'cortos.feria' + ('.exe' if WIN else ''))] + [os.path.join(s, f) for f in os.listdir(s) if f.endswith('.spv')]
    return round(sum(map(os.path.getsize, fs)) / 2**20, 2)


def lee_rama(texto, comunes):
    r, _, a = texto.partition(':')
    o = {**AJUSTES, **comunes, 'env': {}}
    for x in filter(None, a.split(',')):
        k, _, v = x.partition('=')
        if k in AJUSTES:
            o[k] = float(v) if k == 'umbral' else int(v)
        else:
            o['env'][k] = v   # lo que no sea un ajuste llega al programa como variable de entorno
    return texto, r, o


def referencias(escena, o):
    d = os.path.join(FOTOS, f'referencia_{escena["version"]}_{escena["ancho"]}')
    if not os.path.isdir(d):
        sys.exit(f'Falta la referencia {d}: banco.py referencia')
    return {p: np.load(os.path.join(d, p + '.npy')) for p in CENTRO}


def crudos(prog, o, d, refs):
    guarda = os.path.join(FOTOS, 'crudos.json')
    g = json.load(open(guarda)) if os.path.exists(guarda) else {}
    k = prog.rsplit('_', 1)[1] + json.dumps({k: v for k, v in o.items() if k != 'quien'}, sort_keys=True)
    if k not in g:
        pasada(prog, o, 1, ','.join(map(str, CENTRO.values())), d, 0, True)
        g = json.load(open(guarda)) if os.path.exists(guarda) else {}
        g[k] = {p: float(((foto(d, c) - refs[p])**2).mean())**.5 for p, c in CENTRO.items()}
        json.dump(g, open(guarda, 'w'))
    return g[k]


def mide(prog, o, semilla, modo, refs):
    """Una pasada de una rama: {plano: {ms, error, crudo, temblor}}"""
    # Se escribe en una carpeta propia y al acabar pasa a fotos/<quien>_<semilla>, para poder mirarlas
    fin = os.path.join(FOTOS, 'fotos', ''.join(c if c.isalnum() else '_' for c in o['quien']) + f'_{semilla}')
    d = f'{fin}.{os.getpid()}'
    sal = {p: {} for p in CENTRO}
    m = 2 if modo == 'tiembla' else 0
    escena, filas = pasada(prog, o, semilla, ','.join(f'{c - m}-{c + m}' for c in CENTRO.values()), d, 3 if m else 0)
    refs.update(refs or referencias(escena, o))
    for p, c in CENTRO.items():
        f = [x for x in filas if c - m < x['n'] <= c + m] if m else [x for x in filas if x['n'] == c]
        for k in ('trazado', 'limpieza', 'revelado', 'todo'):
            sal[p][k] = st.median(x[k] for x in f)
        e = np.abs(foto(d, c) - refs[p])
        sal[p]['error'] = float(e.mean())
        sal[p]['alto'] = float(np.percentile(e, 99.9))
        if m:
            fs = [foto(d, n) for n in range(c - m, c + m + 1)]
            sal[p]['temblor'] = st.mean(float(np.abs(a - 2 * b + s).mean() / 6**.5) for a, b, s in zip(fs, fs[1:], fs[2:]))
    if not m and semilla == 1:   # el ruido de antes de limpiar se promedia en todos los píxeles: con una pasada sobra
        for p, x in crudos(prog, o, d + '_crudo', refs).items():
            sal[p]['crudo'] = x
    for x in ('', '_crudo'):
        if os.path.isdir(d + x):
            shutil.rmtree(fin + x, ignore_errors=True)
            try:
                os.rename(d + x, fin + x)
            except OSError:
                shutil.rmtree(d + x, ignore_errors=True)
    return {'mb': max(x['mb'] for x in filas), 'grafica': escena['grafica'], 'carga_ms': escena['carga_ms'], 'planos': sal}


def prueba(ramas, contra, semillas, modo, comunes):
    todas = [lee_rama(x, comunes) for x in [contra, *ramas]]
    progs = {r: compila(r) for r in dict.fromkeys(r for _, r, _ in todas)}
    refs, datos = {}, {t: [] for t, _, _ in todas}
    for s in range(1, semillas + 1):
        for texto, r, o in (todas if s % 2 else todas[::-1]):
            o['quien'] = texto
            datos[texto].append(mide(progs[r], o, s, modo, refs))
    A = datos[contra]
    print(f'{A[0]["grafica"]}, {semillas} semillas, {modo}, contra {contra}')
    for texto, r, o in todas[1:]:
        ficha = juzga(texto, A, datos[texto], modo)
        ficha.update(rama=r, contra=contra, huella=progs[r].rsplit('_', 1)[1], ajustes={k: o[k] for k in AJUSTES}, fecha=time.strftime('%Y-%m-%d %H:%M'), modo=modo, semillas=semillas, grafica=A[0]['grafica'],
                     peso_mb=[peso(progs[todas[0][1]]), peso(progs[r])], memoria_mb=[A[0]['mb'], datos[texto][0]['mb']])
        print(f'  memoria {ficha["memoria_mb"][0]} -> {ficha["memoria_mb"][1]} MB, peso {ficha["peso_mb"][0]} -> {ficha["peso_mb"][1]} MB')
        with open(os.path.join(FOTOS, 'historia.jsonl'), 'a', encoding='utf8') as f:
            f.write(json.dumps(ficha, ensure_ascii=False) + '\n')


def juzga(texto, A, B, modo):
    claves = ['todo', 'error'] + (['temblor'] if modo == 'tiembla' else ['crudo'])
    nombres = {'todo': 'tiempo', 'error': 'error', 'temblor': 'temblor', 'crudo': 'ruido sin limpiar'}
    print(f'\n== {texto}\n{"plano":10}' + ''.join(f'{nombres[k]:>34}' for k in claves))
    tabla, malos, ganas = {}, [], {k: [] for k in claves}
    for p in CENTRO:
        linea = f'{p:10}'
        tabla[p] = {}
        for k in claves:
            x = [math.log(b['planos'][p][k] / a['planos'][p][k]) for a, b in zip(A, B) if k in a['planos'][p]]
            d, r = 100 * (math.exp(st.mean(x)) - 1), 100 * (st.stdev(x) / len(x)**.5 if len(x) > 1 else 0 if k == 'crudo' else .03)
            tabla[p][k] = [round(st.mean(a['planos'][p][k] for a in A if k in a['planos'][p]), 3), round(st.mean(b['planos'][p][k] for b in B if k in b['planos'][p]), 3), round(d, 2), round(r, 2)]
            ganas[k].append(st.mean(x))
            # lo de antes de limpiar informa, no decide
            mal = k != 'crudo' and d > MARGEN + 1.5 * r
            if mal:
                malos.append(f'{p}: {nombres[k]} {d:+.1f} %')
            linea += f'{tabla[p][k][0]:11.2f}{tabla[p][k][1]:9.2f}{d:+7.1f}±{r:.1f}{"!" if mal else " "}'.rjust(34)
        print(linea)
    media = {k: round(100 * (math.exp(st.mean(v)) - 1), 2) for k, v in ganas.items()}
    # Rayos que harían falta para el mismo ruido, por lo que tarda cada uno: por debajo de cero, el motor rinde más
    if 'crudo' in media:
        media['coste a igual ruido'] = round(100 * ((1 + media['todo'] / 100) * (1 + media['crudo'] / 100)**2 - 1), 2)
    gana = min(media['todo'], media['error'], media.get('temblor', 0)) < -MARGEN
    v = 'ENTRA' if not malos and gana else 'NO ENTRA'
    print('media     ' + ', '.join(f'{nombres.get(k, k)} {x:+.1f} %' for k, x in media.items()))
    print(f'{v}' + (': ' + '; '.join(malos) if malos else '' if gana else ': no gana nada'))
    return {'quien': texto, 'veredicto': v, 'malos': malos, 'media': media, 'planos': tabla}


def referencia(semillas, pausa, comunes):
    """Media de varias pasadas con muchos rayos y otros números al azar: así tampoco lleva las manías del limpiador en una sola imagen."""
    prog = compila('base')
    o = {**AJUSTES, **comunes, 'instantes': 32, 'muestras': 16, 'cristal': 4}
    cuenta, suma, d = os.path.join(FOTOS, 'referencia_cuenta.json'), {}, None
    hechas = json.load(open(cuenta)) if os.path.exists(cuenta) else {}
    for s in range(1, semillas + 1):
        t = time.time()
        tmp = os.path.join(FOTOS, 'referencia_tmp')
        for p, c in CENTRO.items():   # de uno en uno, para soltar la gráfica entre medias
            if s <= hechas.get('semillas', 0):
                continue
            escena, _ = pasada(prog, o, 100 + s, str(c), tmp)
            suma[p] = suma.get(p, 0) + foto(tmp, c)
            time.sleep(pausa)
        if s <= hechas.get('semillas', 0):
            d = os.path.join(FOTOS, hechas['carpeta'])
            suma = {p: np.load(os.path.join(d, p + '.npy')) * s for p in CENTRO}
            continue
        d = os.path.join(FOTOS, f'referencia_{escena["version"]}_{escena["ancho"]}')
        os.makedirs(d, exist_ok=True)
        json.dump({'semillas': s, 'carpeta': os.path.basename(d)}, open(cuenta, 'w'))
        if os.path.exists(os.path.join(FOTOS, 'crudos.json')):   # se midieron contra la anterior
            os.remove(os.path.join(FOTOS, 'crudos.json'))
        for p in CENTRO:
            np.save(os.path.join(d, p + '.npy'), (suma[p] / s).astype(np.float32))
            Image.fromarray(np.clip(suma[p] / s + .5, 0, 255).astype(np.uint8)).save(os.path.join(d, p + '.png'))
        print(f'referencia: {s} de {semillas}, {time.time() - t:.0f} s', flush=True)


def perfil(rama, comunes):
    r, o = lee_rama(rama, comunes)[1:]
    escena, filas = pasada(compila(r), o, 1, ','.join(f'{c - 1}-{c + 1}' for c in CENTRO.values()), os.path.join(FOTOS, 'fotos', 'perfil'), 3)
    print(f'{escena["grafica"]}, carga {escena["carga_ms"]} ms')
    for p, c in CENTRO.items():
        f = [x for x in filas if c - 1 < x['n'] <= c + 1]
        print(f'{p:10}' + ''.join(f'  {k} {st.mean(x[k] for x in f):8.1f}' for k in f[0] if k != 'n'))


def main(args):
    o, comunes, sueltos = {'contra': 'base', 'semillas': None, 'modo': 'chispa', 'pausa': 0}, {}, []
    for x in args:
        k, s, v = x.partition('=')
        if s and k in o:
            o[k] = v
        elif s and k in AJUSTES:
            comunes[k] = float(v) if k == 'umbral' else int(v)
        else:
            sueltos.append(x)
    os.makedirs(FOTOS, exist_ok=True)
    n = lambda d: int(o['semillas'] or d)
    match sueltos:
        case ['prueba', *ramas] if ramas and o['modo'] in ('chispa', 'tiembla'):
            prueba(ramas, o['contra'], n(3 if o['modo'] == 'chispa' else 2), o['modo'], comunes)
        case ['referencia']:
            referencia(n(4), float(o['pausa']), comunes)
        case ['compila', *ramas] if ramas:
            for r in ramas:
                print(r, compila(r))
        case ['perfil', rama]:
            perfil(rama, comunes)
        case ['historia']:
            for x in open(os.path.join(FOTOS, 'historia.jsonl'), encoding='utf8'):
                f = json.loads(x)
                print(f'{f["fecha"]}  {f["veredicto"]:8}  {f["quien"]:40} {f["modo"]:8} ' + ', '.join(f'{k} {v:+.1f} %' for k, v in f['media'].items()) + f'  [{f["grafica"]}]')
        case _:
            print('\n'.join(x[2:] for x in open(os.path.abspath(__file__), encoding='utf8').read().split('import ctypes')[0].splitlines()))
            sys.exit(2)


main(sys.argv[1:])
