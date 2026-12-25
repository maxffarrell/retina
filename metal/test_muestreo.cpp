#include "muestreo.hpp"
#include <cassert>

int main() {
    Escena e{};
    e.ancho = 1920; e.alto = 1080; e.trozos = 8; e.muestras = 2; e.reparto = 1;
    Muestreo simple(e);
    assert(!simple.guia && !simple.ruleta && !simple.cache && !simple.cola);
    assert(simple.rondas == 1 && !simple.actualiza_guia(0));
    e.cab.opciones = (1u << 25) | (1u << 26) | (1u << 27);
    Muestreo a(e);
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
}
