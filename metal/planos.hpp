// Imágenes intermedias de la sesión. El cabecero CNDL lo escribe Blood.
// El volumen de cada plano depende de la resolución validada por el host.
#pragma once
#include <fstream>
#include <stdexcept>
#include <string>

inline void escribe_planos(const std::string& ruta, size_t px, const void* planos, const void* pasos) {
    std::ofstream f(ruta, std::ios::binary);
    f.write(static_cast<const char*>(planos), px * 36);
    if (pasos) f.write(static_cast<const char*>(pasos), px * 20);
    f.close();
    if (!f) throw std::runtime_error("No se pudo guardar el crudo");
}

inline void lee_planos(const std::string& ruta, size_t px, void* planos, void* pasos) {
    std::ifstream f(ruta, std::ios::binary);
    f.read(static_cast<char*>(planos), px * 36);
    if (pasos) f.read(static_cast<char*>(pasos), px * 20);
    if (!f || f.peek() != std::char_traits<char>::eof() || f.bad())
        throw std::runtime_error("Tamaño de crudo incorrecto");
}
