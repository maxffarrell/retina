// Puntos sueltos, antes de limpiar. Un camino raro que encuentra mucha luz deja un punto que el limpiador toma por detalle. Se rebaja
// solo si está solo: donde un vidrio concentra la luz hay muchos puntos así, entre todos hacen el dibujo y el limpiador sabe unirlos.
// Se usa el plano donde el limpiador dejará su resultado, en tres partes de un decimal por píxel: la luz de la muestra más fuerte de cada
// uno dentro de su instante, que trae el trazador; la parte que le sobra; y, por bloques de 8×8, la suma de lo que sobra en cada uno.
const float SUELTO = 2.;   // veces que un punto puede superar al segundo más fuerte de los 24 de alrededor
const float DESTACA = 1.;  // y lo que le sobra ha de ser al menos esto, en veces la luz de su sitio
const float SOLO = 4.;     // está solo si lo que sobra a los demás puntos de su zona no suma tantas veces lo suyo
const int ZONA = 5;        // casillas de 16×16 a cada lado: unos 88 píxeles
// Cada bloque lee una vez sus 8×8 píxeles y los dos de alrededor, y los comparte. Si cada píxel lee los 25 por su cuenta, la regla cuesta el doble.
const uint BLOQUE = 8u, BORDE = 2u, FILA = BLOQUE + 2u * BORDE;
shared float s_luz[FILA * FILA], s_sobra[BLOQUE * BLOQUE];

// Cuánto le sobra a cada píxel del bloque, y a todo él
void puntos_mide() {
  Vec3s c = Vec3s(pc.de); Decimales D = Decimales(pc.brillo); uint n1 = pc.rde.x * pc.rde.y; ivec2 t = ivec2(pc.rde), o = ivec2(gl_WorkGroupID.xy * BLOQUE) - int(BORDE); uint yo = gl_LocalInvocationIndex;
  for (uint j = yo; j < FILA * FILA; j += BLOQUE * BLOQUE) {
    ivec2 u = o + ivec2(j % FILA, j / FILA); s_luz[j] = any(lessThan(u, ivec2(0))) || any(greaterThanEqual(u, t)) ? 0. : pc.fuerza * D.d[u.y * t.x + u.x];
  }
  barrier();
  ivec2 p = ivec2(gl_GlobalInvocationID.xy); uint centro = (gl_LocalInvocationID.y + BORDE) * FILA + gl_LocalInvocationID.x + BORDE;
  float a = 0., b = 0., q = 0.;   // a y b, las dos mayores de los 24 de alrededor
  for (uint i = 0u; i < 25u; i++) { if (i == 12u) continue; float x = s_luz[centro - 2u * FILA - 2u + (i / 5u) * FILA + i % 5u]; if (x > a) { b = a; a = x; } else b = max(b, x); }
  float sobra = s_luz[centro] - SUELTO * b;   // fuera de la imagen nunca sobra nada
  if (sobra > 0.) {
    float luz = lum(c.d[p.y * t.x + p.x]), suma = 0., alto = 0., n = 0.; sobra = min(sobra, luz);   // la luz de su sitio, sin contar el vecino más fuerte
    for (int i = 0; i < 25; i++) {
      ivec2 u = p + ivec2(i % 5, i / 5) - 2; if (i == 12 || any(lessThan(u, ivec2(0))) || any(greaterThanEqual(u, t))) continue;
      float x = lum(c.d[u.y * t.x + u.x]); suma += x; alto = max(alto, x); n += 1.;
    }
    if (sobra * (n - 1.) < DESTACA * (suma - alto)) sobra = 0.;
    q = max(sobra, 0.) / max(luz, 1e-9);
  }
  s_sobra[yo] = q > 0. ? sobra : 0.; barrier();
  float todo = 0.; for (uint i = 0u; i < BLOQUE * BLOQUE; i++) todo += s_sobra[i];
  if (todo > 0. && all(lessThan(p, t))) D.d[n1 + p.y * t.x + p.x] = q;
  if (yo == 0u) D.d[2u * n1 + gl_WorkGroupID.y * ((pc.rde.x + BLOQUE - 1u) / BLOQUE) + gl_WorkGroupID.x] = todo;
}

// Si está solo, se rebaja
void puntos_rebaja(uvec2 p, uint k) {
  Decimales D = Decimales(pc.brillo); uint n1 = pc.rde.x * pc.rde.y; ivec2 m = ivec2((pc.rde + BLOQUE - 1u) / BLOQUE), v = ivec2(p / BLOQUE); if (!(D.d[2u * n1 + v.y * m.x + v.x] > 0.)) return;
  float q = D.d[n1 + k]; if (!(q > 0.)) return;
  float mio = q * lum(Vec3s(pc.a).d[k]), otros = -mio; ivec2 a = max((v / 2 - ZONA) * 2, ivec2(0)), b = min((v / 2 + ZONA) * 2 + 1, m - 1);
  for (int y = a.y; y <= b.y; y++) for (int x = a.x; x <= b.x; x++) otros += D.d[2u * n1 + y * m.x + x];
  if (otros < SOLO * mio) Vec3s(pc.a).d[k] *= 1. - q;
}
