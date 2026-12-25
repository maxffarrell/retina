#include "planos.hpp"
#include <array>
#include <cassert>

int main(int argc, char** argv) {
    assert(argc == 2);
    constexpr size_t px = 5;
    std::array<char, px*36> luz{}, original{};
    std::array<char, px*20> guia{}, pasos{};
    for (size_t i = 0; i < original.size(); ++i) original[i] = char(i);
    for (size_t i = 0; i < pasos.size(); ++i) pasos[i] = char(255-i);
    for (bool movimiento : {false, true}) {
        escribe_planos(argv[1], px, original.data(), movimiento ? pasos.data() : nullptr);
        lee_planos(argv[1], px, luz.data(), movimiento ? guia.data() : nullptr);
        assert(luz == original && (!movimiento || guia == pasos));
        bool rechazo = false;
        try { lee_planos(argv[1], px, luz.data(), movimiento ? nullptr : guia.data()); }
        catch (const std::runtime_error&) { rechazo = true; }
        assert(rechazo);
    }
}
