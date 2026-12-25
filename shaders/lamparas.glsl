// Fuentes de Blender sin geometría visible para la cámara. La tabla sigue
// a los faroles en la misma zona de subida, con 80 bytes por lámpara.
struct LamparaG {
  vec3 p; float radio;
  vec3 eje; float alcance;
  vec3 luz; uint tipo;   // punto, foco, sol, rectángulo, elipse
  vec3 u; float borde;
  vec3 v; float transicion;
};
layout(buffer_reference, scalar) readonly buffer Lamparas { LamparaG d[]; };
LamparaG lampara(uint i) {
  return Lamparas(T_.faroles + 32ul * uint64_t(T_.n_faroles)).d[i];
}

// KHR_lights_punctual especifica atenuación cuadrática en los cosenos.
// La ficha de Blender guarda además su mezcla, que usa smoothstep.
float apertura(LamparaG l, vec3 d, float distancia2) {
  float a = 1.;
  if (l.alcance > 0.) {
    float q = distancia2 / (l.alcance * l.alcance);
    a = max(0., 1. - q * q);
  }
  if (l.tipo == 1u) {
    float c = -dot(l.eje, d) - l.borde;
    float t = clamp(c / max(abs(l.transicion), 1e-8), 0., 1.);
    a *= t * t * (l.transicion < 0. ? 3. - 2. * t : 1.);
  }
  return a;
}

vec3 cono_luz(vec3 eje, float ancho, vec2 u) {
  float t = u.x * ancho, r = sqrt(max(0., t * (2. - t)));
  float a = 2. * PI * u.y;
  return base(eje) * vec3(r * cos(a), r * sin(a), 1. - t);
}

float area_lampara(LamparaG l) {
  return length(cross(l.u, l.v)) * (l.tipo == 4u ? PI * .25 : 1.);
}

// Para radios pequeños, 1-cos(a) pierde toda la precisión en float.
float ancho_cono(float s2) { return s2 / (1. + sqrt(max(0., 1. - s2))); }

// Distancia al primer cruce con una lámpara esférica, también desde su interior.
float distancia_bola(vec3 centro, vec3 d, float radio) {
  float a = dot(centro, d);
  vec3 r = centro - a * d;
  float det = radio * radio - dot(r, r);
  if (det < 0.) return -1.;
  float t = sqrt(det);
  return a > t ? a - t : a + t;
}

// Devuelve radiancia dividida por la densidad de muestreo en ángulo sólido.
// Densidad cero identifica una fuente puntual o un sol de radio nulo.
vec3 toma_lampara(LamparaG l, vec3 p, out vec3 d, out float lejos, out float pl) {
  pl = 0.; lejos = 1e6;
  if (l.tipo == 2u) {
    d = -l.eje;
    if (l.radio <= 0.) return l.luz;
    float s = sin(l.radio), ancho = ancho_cono(s * s);
    d = cono_luz(d, ancho, azar2());
    pl = 1. / (2. * PI * ancho);
    return l.luz * (2. / (2. - ancho));
  }
  vec3 q = l.p - p;
  if (l.tipo >= 3u) {
    vec2 a = azar2();
    if (l.tipo == 4u) {
      float ang = 2. * PI * a.y;
      a = .5 * sqrt(a.x) * vec2(cos(ang), sin(ang));
    } else a -= .5;
    q += a.x * l.u + a.y * l.v;
    float t2 = dot(q, q);
    lejos = sqrt(t2); d = q / max(lejos, 1e-12);
    float c = -dot(l.eje, d), area = area_lampara(l);
    if (c <= 0. || area <= 0. || t2 <= 0.) return vec3(0.);
    pl = t2 / (c * area);
    return l.luz * (c / (PI * t2));
  }
  float d2 = dot(q, q), r2 = l.radio * l.radio;
  lejos = sqrt(d2); d = q / max(lejos, 1e-12);
  if (r2 == 0.) return l.luz * (apertura(l, d, d2) / max(1e-20, d2));
  float ancho = d2 <= r2 ? 2. : ancho_cono(r2 / d2);
  d = cono_luz(d2 <= r2 ? vec3(0., 0., 1.) : d, ancho, azar2());
  lejos = distancia_bola(q, d, l.radio);
  if (lejos <= 0.) return vec3(0.);
  pl = 1. / (2. * PI * ancho);
  return l.luz * (2. * ancho * apertura(l, d, d2) / r2);
}

// Peso de la segunda técnica de muestreo cuando el camino iniciado en la
// superficie encuentra un emisor. El cristal especular solo usa esta técnica.
float peso_luz(float p, float q) {
  if (p <= 0.) return 1.;
  float r = q / p;
  return 1. / (1. + r * r);
}

#ifdef LUCES_BLENDER
#include "lamparas_blender.glsl"
#endif

vec3 golpe_lampara(LamparaG l, vec3 p, vec3 d, float limite, float pdf) {
  vec3 q = l.p - p;
#ifdef LUCES_BLENDER
  uint marcas = l.tipo;
  if (L_FUNCIONES != 1u) l.tipo &= L_TIPO;
  if (es_disco(marcas, l.radio)) return golpe_disco(l, marcas, q, d, limite, pdf);
#endif
  if (l.tipo >= 3u) {
    float c = -dot(l.eje, d), area = area_lampara(l);
    if (c <= 0. || area <= 0.) return vec3(0.);
    float t = -dot(l.eje, q) / c;
    if (t <= 0. || t >= limite) return vec3(0.);
    vec3 x = t * d - q;
    vec3 n = cross(l.u, l.v);
    vec2 a = vec2(dot(cross(x, l.v), n), dot(cross(l.u, x), n)) / dot(n, n);
    if (l.tipo == 4u ? dot(a, a) > .25 : max(abs(a.x), abs(a.y)) > .5) return vec3(0.);
#ifdef LUCES_BLENDER
    if (L_CAIDA) l.luz *= caida_lampara(l, marcas, t);
#endif
    return l.luz * (peso_luz(pdf, t * t / (c * area)) / (PI * area));
  }
  if (l.radio <= 0.) return vec3(0.);
  if (l.tipo == 2u) {
    if (limite < 1e6 || -dot(l.eje, d) <= cos(l.radio)) return vec3(0.);
    float s = sin(l.radio);
    return l.luz * (peso_luz(pdf, 1. / (2. * PI * ancho_cono(s*s))) / (PI * s*s));
  }
  float t = distancia_bola(q, d, l.radio);
  if (t <= 0. || t >= limite) return vec3(0.);
#ifdef LUCES_BLENDER
  if (L_CAIDA) l.luz *= caida_lampara(l, marcas, t);
#endif
  float d2 = dot(q,q), r2 = l.radio * l.radio;
  float ancho = d2 <= r2 ? 2. : ancho_cono(r2 / d2);
  return l.luz * (apertura(l, d, d2) * peso_luz(pdf, 1. / (2. * PI * ancho)) / (PI * r2));
}

// Cuánto deja pasar el aire hasta una lámpara que está en el camino del rayo. El humo que tenga detrás no la apaga.
// `bruma`: si cuenta la lejana, que solo la ve la cámara. Como al cielo, al sol no lo tapa.
float aire(LamparaG l, vec3 p, vec3 d, bool bruma) {
  vec3 q = l.p - p; float t; uint tipo = l.tipo;
#ifdef LUCES_BLENDER
  tipo &= L_TIPO;
  if (tipo < 2u && es_disco(l.tipo, l.radio)) t = dot(q, q) / dot(q, d); else
#endif
  t = tipo == 2u ? 1e6 : tipo >= 3u ? dot(l.eje, q) / dot(l.eje, d) : distancia_bola(q, d, l.radio);
  float v = bruma && tipo != 2u && T_.bruma_densidad > 0. ? exp(-T_.bruma_densidad * t) : 1.;
  return CON_CAJAS ? v * cruza_humo(p, d, t) : v;
}

#ifdef LUCES_BLENDER
vec3 reflejo_lamparas(vec3 p, vec3 d, float limite, float pdf, bool camara, bool bruma) {
  vec3 suma = vec3(0.);
  for (uint i = 0u; i < T_.n_lamparas; ++i) {
    LamparaG l = lampara(i);
    if (L_VISIBLES && camara ? (l.tipo & L_CAMARA) == 0u : L_DIRECTAS && (l.tipo & L_SIN_MIS) != 0u) continue;
    vec3 luz = golpe_lampara(l, p, d, limite, pdf);
    suma += CON_HUMO && lum(luz) > 0. ? luz * aire(l, p, d, bruma) : luz;
  }
  return suma;
}
#else
vec3 reflejo_lamparas(vec3 p, vec3 d, float limite, float pdf, bool bruma) {
  vec3 suma = vec3(0.);
  for (uint i = 0u; i < T_.n_lamparas; ++i) {
    LamparaG l = lampara(i);
    vec3 luz = golpe_lampara(l, p, d, limite, pdf);
    suma += CON_HUMO && lum(luz) > 0. ? luz * aire(l, p, d, bruma) : luz;
  }
  return suma;
}
#endif
