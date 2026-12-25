#include "limpia.hpp"
#include <cassert>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    int cola = 0;
    constexpr size_t plano = 7 * 5 * 3;
    float datos[plano * 4]{};
    auto rechaza = [&](const char* texto, size_t bytes = sizeof(datos)) {
        try {
            Limpiador l(&cola, datos, bytes, 7, 5);
            l.pasa();
            assert(false);
        } catch (const std::runtime_error& e) {
            assert(std::string(e.what()).find(texto) != std::string::npos);
        }
    };
    setenv("METAL_OIDN", "/no-existe-oidn.dylib", 1);
    rechaza("METAL_OIDN");
    setenv("METAL_OIDN", argv[1], 1);
    // Conserva cargada la biblioteca entre casos para detectar recursos sueltos.
    void* dll = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    assert(dll);
    rechaza("cuatro planos", sizeof(datos) - 1);
    for (auto tipo : {"dispositivo", "memoria", "filtro", "preparar", "ejecutar"}) {
        setenv("FALLO_OIDN", tipo, 1);
        rechaza("fallo previsto");
    }
    unsetenv("FALLO_OIDN");
    {
        Limpiador l(&cola, datos, sizeof(datos), 7, 5);
        l.pasa_auxiliares();
        assert(datos[plano] == 1 && datos[2 * plano] == 1 && datos[3 * plano] == 0);
        l.pasa_luz();
        assert(datos[3 * plano] == 1);
        l.pasa();
        assert(datos[0] == 0 && datos[plano] == 2 && datos[2 * plano] == 2 && datos[3 * plano] == 2);
    }
    dlclose(dll);
}
