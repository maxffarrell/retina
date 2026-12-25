#include "muestreo.hpp"
#include <cassert>

int main() {
    Escena e{};
    e.ancho = 1920; e.alto = 1080; e.trozos = 8; e.muestras = 2; e.reparto = 1;
    Muestreo simple(e);
    assert(!simple.guia && !simple.ruleta && !simple.cache && !simple.cola);
    assert(simple.rondas == 1 && !simple.actualiza_guia(0));
    e.cab.opciones = (1u << 20) | (1u << 26);
    Muestreo exacto(e);
    assert(exacto.rebaja && !exacto.cache);
    e.cab.opciones = (1u << 25) | (1u << 26) | (1u << 27);
    Muestreo a(e);
    assert(!a.rebaja);
    e.paso = 1;
    Escena otra = e;
    otra.paso++;
    otra.cab.opciones_2 = 4;
    assert(e.siguiente(otra) && !e.mismo_programa(otra));
    assert(Muestreo(otra).cache_px() == ((19u << 24) | 16u));
    otra.lado_cache = 7;
    assert(!e.siguiente(otra) && Muestreo(otra).cache_px() == ((19u << 24) | 7u));
    otra.lado_cache = e.lado_cache;
    otra.cab.opciones ^= (1u << 26);
    assert(!e.siguiente(otra));
    assert(a.guia == 120 * 68 * 811 * 4 && a.ruleta == 240 * 135 * 20);
    assert(a.cache == 36 << 19 && a.exponente == 19);
    assert(!a.actualiza_ruleta(0) && a.actualiza_ruleta(1) && !a.actualiza_ruleta(7));
    e.trozos = 64;
    Muestreo b(e);
    assert(b.exponente == 20);
    for (uint32_t i = 0; i < 64; ++i)
        assert(b.actualiza_guia(i) == (i == 0 || i == 1 || i == 3 || i == 7 || i == 15));
    e.ancho = 13; e.alto = 17; e.reparto = 4; e.cristal = 8;
    Muestreo c(e);
    assert(c.rondas == 8 && c.cola == 16 + 4 * 7 * 9);
    e.ancho = 16384; e.alto = 16384; e.muestras = 128;
    Muestreo d(e);
    assert(d.exponente == 23 && d.filas == 2 && d.cola == 16 + 4 * 8192);

    // Cada fase cubre una esquina distinta. Un mapa añade un turno
    // para las baldosas sin entrelazar, con su propio centro de exposición.
    for (auto fases : {2u, 4u}) for (auto trozos : {2u, 3u, 8u}) {
        e.fases = fases;
        e.trozos = trozos;
        e.baldosas = {0, 1};
        unsigned centros = 0;
        for (unsigned t = 0; t < trozos; ++t) {
            unsigned vistas = 0;
            for (unsigned i = 0; i < e.turnos(); ++i) {
                auto k = t * e.turnos() + i;
                auto r = e.ronda(k);
                if (i == fases) assert(r == 22);
                else vistas |= 1u << (r - (fases == 2 ? 16 : 18));
                centros += e.central(k);
            }
            assert(vistas == (1u << fases)-1);
        }
        assert(centros == 2);
    }
}
