#include "zona.hpp"
#include <cassert>
#include <iostream>
#include <vector>

int main() {
    ZonaMetal completa(105, 63, nullptr, false, false);
    assert(completa.para(4).ancho == 105 && completa.para(4).alto == 63);
    ZonaMetal fria(105, 63, "13,11,59,63,2", false, true);
    assert(fria.para(0).ancho == 105 && fria.para(1).ancho == 105);
    Rectangulo recorte = fria.para(2);
    assert(recorte.x == 12 && recorte.y == 10 && recorte.ancho == 48 && recorte.alto == 53);
    ZonaMetal caliente(105, 63, "13,11,59,63,0", true, false);
    assert(caliente.para(0).x == 13 && caliente.para(0).ancho == 46);
    for (auto s : {"", "1,2,3,4", "0,0,106,60,2", "0,0,10,60,0", "4,3,4,5,2",
                   "0,-1,10,60,2", "0,0,10,60,2,", "4294967296,2,3,4,2"}) {
        bool mal = false;
        try { ZonaMetal z(105, 63, s, false, false); }
        catch (const std::runtime_error&) { mal = true; }
        assert(mal);
    }
    // Reproduce el cálculo de px de trazador.comp. Todas las rondas de una
    // postura deben escribir una vez cada subpíxel y ninguno fuera.
    for (unsigned fases : {1, 2, 4}) {
        std::vector<unsigned> cuentas(120*80);
        auto z = ZonaMetal(120, 80, "26,14,94,62,0", true, false).para(0);
        for (unsigned k = 0; k < fases; ++k) {
            auto d = z.hilos(fases == 1 ? 22 : (fases == 2 ? 16 : 18) + k);
            for (unsigned y = d.y; y < d.y + d.alto; ++y) {
                for (unsigned x = d.x; x < d.x + d.ancho; ++x) {
                    unsigned i = fases == 1 ? x : 2*x + ((k ^ (fases == 2 ? y : 0)) & 1);
                    unsigned j = fases == 4 ? 2*y + ((k ^ (k >> 1)) & 1) : y;
                    ++cuentas.at(j * 120 + i);
                }
            }
        }
        for (unsigned y = 0; y < 80; ++y)
            for (unsigned x = 0; x < 120; ++x)
                assert(cuentas[y*120+x] == unsigned(x>=26 && y>=14 && x<94 && y<62));
    }
    std::cout << "ok   zonas y rondas de trazado\n";
}
