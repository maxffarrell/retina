#pragma once
#include <cstdint>
#include <cmath>
#include <fstream>
#include <stdexcept>
#include <string>

// El caché local solo usa el PFM lineal que escribe el ejecutor.
inline void lee_pfm(const char* archivo, uint32_t ancho, uint32_t alto, float* rgb) {
    std::ifstream f(archivo, std::ios::binary | std::ios::ate);
    auto cab = "PF\n" + std::to_string(ancho) + " " + std::to_string(alto) + "\n-1.0\n";
    const size_t fila = size_t(ancho)*3;
    if (!f || f.tellg() != std::streamoff(cab.size() + fila*alto*sizeof(float)))
        throw std::runtime_error("Tamaño incorrecto del PFM");
    std::string leida(cab.size(), ' ');
    if (!f.seekg(0).read(leida.data(), leida.size()) || leida != cab)
        throw std::runtime_error("Formato o resolución del PFM incorrectos");
    for (size_t y = alto; y; --y) {
        float* p = rgb + (y-1)*fila;
        if (!f.read(reinterpret_cast<char*>(p), fila*sizeof(float)))
            throw std::runtime_error("Falta una fila del PFM");
        for (size_t x = 0; x < fila; ++x)
            if (!std::isfinite(p[x])) throw std::runtime_error("PFM no finito");
    }
}
