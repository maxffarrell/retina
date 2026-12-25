#include "escena.hpp"
#include <cassert>
#include <fstream>
#include <iostream>
#include <optional>

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    std::optional<Escena> anterior;
    for (int i = 1; i < argc; ++i) {
        std::ifstream f(argv[i], std::ios::binary | std::ios::ate);
        if (!f || f.tellg() <= 0) return 1;
        std::vector<char> b(static_cast<size_t>(f.tellg()));
        if (!f.seekg(0).read(b.data(), b.size())) return 1;
        auto e = analiza(b.data(), b.size());
        std::cout << argv[i] << " " << e.ancho << "x" << e.alto << " "
                  << e.objetos.size() << " objetos, " << e.mallas.size() << " mallas\n";
        if (e.paso > 1) assert(anterior && anterior->siguiente(e));
        if (e.paso) anterior = e;
        if (e.causticas) assert(e.n_cristales && e.cristales < b.size());
        // Los casos de corrupción usan los campos del triángulo de prueba.
        if (b.size() != 768) continue;
        assert(e.ancho == 32 && e.alto == 24 && e.trozos == 2 && e.muestras == 4);
        assert(e.objetos.at(0).matriz[11] == -2 && e.mallas.at(0).vertices == 3);
        auto rechaza = [](const auto& entrada) {
            try { analiza(entrada.data(), entrada.size()); }
            catch (const std::runtime_error&) { return; }
            throw std::runtime_error("Se aceptó una toma inválida");
        };
        for (int pos : {0, 16, 40, 72, 64+136, 64+172, 456, 472, 504, 736}) {
            auto mala = b;
            std::memset(mala.data() + pos, 255, 4);
            rechaza(mala);
        }
        auto corta = b;
        corta.pop_back();
        rechaza(corta);
        constexpr uint64_t gpu = 1ull << 34;
        e.reubica(b.data(), gpu, 100, 200, 300);
        auto lee = [&](int offset) {
            uint64_t valor;
            std::memcpy(&valor, b.data() + offset, 8);
            return valor;
        };
        assert(lee(72) == gpu + 472 && lee(80) == gpu + 520 && lee(88) == 0);
        assert(lee(96) == 100 && lee(104) == 200 && lee(112) == 300);
        assert(lee(472) == gpu + 640 && lee(488) == gpu + 736 && lee(496) == 0);
    }
}
