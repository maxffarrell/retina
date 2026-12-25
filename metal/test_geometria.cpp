#include "geometria_plan.hpp"
#include <cassert>

int main() {
    Escena a{};
    a.mallas = {{0, 96, 3, 1}, {112, 176, 2, 1, true}};
    a.objetos = {{{}, 0xff000000u, 0, 0}, {{}, 0xff000001u, 0, 1}};
    std::vector<uint8_t> x(180);
    x[100] = 1;
    x[104] = 2;
    Escena b = a;
    for (auto& m : b.mallas) { m.verts += 32; m.indices += 32; }
    std::vector<uint8_t> y(32+x.size());
    std::memcpy(y.data()+32, x.data(), x.size());
    auto plan = [&]{ return PlanGeometria(a, x.data(), b, y.data()); };
    b.revelado.exposicion = 3;
    y[0] = 2;
    assert(plan().conjunto && plan().repetidas == 2);
    for (auto i : {0, 64, 100, 104, 112, 124, 156, 176}) {
        y[32+i] ^= 1;
        auto p = plan();
        assert(!p.conjunto && p.repetidas == 1);
        assert(!p.conserva[i >= 112] && p.conserva[i < 112]);
        y[32+i] ^= 1;
    }
    b.objetos[0].matriz[3] = 1;
    assert(!plan().conjunto && plan().repetidas == 2);
    b.objetos = a.objetos;
    b.objetos[1].flags = 8u << 24;
    assert(!plan().conjunto);
    b.objetos = a.objetos;
    b.objetos[0].id_mascara ^= 1u << 24;
    assert(!plan().conjunto);
    b.objetos = a.objetos;
    b.objetos.push_back(a.objetos[0]);
    assert(!plan().conjunto);
    b.objetos = a.objetos;
    b.mallas[1].curvas = false;
    assert(!plan().conjunto && plan().repetidas == 1);
    b.mallas[0].triangulos++;
    assert(plan().repetidas == 0);
    b.mallas[0].triangulos--;
    b.mallas.pop_back();
    b.objetos.pop_back();
    assert(!plan().conjunto && plan().repetidas == 1);
    auto inverso = PlanGeometria(b, y.data(), a, x.data());
    assert(!inverso.conjunto && inverso.repetidas == 1 && !inverso.conserva[1]);
}
