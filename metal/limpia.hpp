#pragma once
#include <cstdint>
#include <cstdlib>
#include <dlfcn.h>
#include <memory>
#include <stdexcept>
#include <string>

// La misma secuencia de tres filtros de motor/limpia.blood, con la cola y
// el búfer Metal del trazador. No se enlaza OIDN si no se pide la limpieza.
class Limpiador {
    struct Cierra {
        void operator()(void* p) const { dlclose(p); }
    };
    using Biblioteca = std::unique_ptr<void, Cierra>;
    using Suelta = void (*)(void*);
    using Recurso = std::unique_ptr<void, Suelta>;

    static Biblioteca abre() {
        const char* ruta = std::getenv("METAL_OIDN");
        constexpr int modo = RTLD_NOW | RTLD_LOCAL;
        Biblioteca dll(dlopen(ruta ? ruta : "libOpenImageDenoise.2.dylib", modo));
        if (!dll && !ruta) dll.reset(dlopen("/opt/homebrew/lib/libOpenImageDenoise.2.dylib", modo));
        if (!dll) throw std::runtime_error(std::string("Falta Open Image Denoise 2 con Metal (METAL_OIDN): ") + dlerror());
        return dll;
    }

    template<class F> F busca(const char* nombre) const {
        auto f = dlsym(dll.get(), nombre);
        if (!f) throw std::runtime_error(std::string("Falta en OIDN: ") + nombre);
        return reinterpret_cast<F>(f);
    }

    // API C de OIDN 2. Se resuelve antes de crear recursos. Al cerrar, primero
    // se liberan los filtros, después el búfer y el dispositivo y al final la biblioteca.
    Biblioteca dll = abre();
    using Accion = void (*)(void*);
    using Imagen = void (*)(void*, const char*, void*, int, size_t, size_t, size_t, size_t, size_t);
    static constexpr int rgb = 3; // OIDN_FORMAT_FLOAT3
    void* (*nuevo)(void* const*, int) = busca<decltype(nuevo)>("oidnNewMetalDevice");
    int (*error)(void*, const char**) = busca<decltype(error)>("oidnGetDeviceError");
    Accion activa = busca<Accion>("oidnCommitDevice");
    void* (*importa)(void*, void*) = busca<decltype(importa)>("oidnNewSharedBufferFromMetal");
    void* (*filtro)(void*, const char*) = busca<decltype(filtro)>("oidnNewFilter");
    Imagen pon = busca<Imagen>("oidnSetFilterImage");
    void (*marca)(void*, const char*, bool) = busca<decltype(marca)>("oidnSetFilterBool");
    void (*entero)(void*, const char*, int) = busca<decltype(entero)>("oidnSetFilterInt");
    Accion prepara = busca<Accion>("oidnCommitFilter");
    Accion ejecuta = busca<Accion>("oidnExecuteFilter");
    Suelta quita = busca<Suelta>("oidnReleaseFilter");
    Recurso dispositivo{nullptr, busca<Suelta>("oidnReleaseDevice")};
    Recurso memoria{nullptr, busca<Suelta>("oidnReleaseBuffer")};
    Recurso albedo{nullptr, quita}, normal{nullptr, quita}, luz{nullptr, quita};

    void mira(const char* donde, bool valido = true) const {
        const char* mensaje = nullptr;
        int codigo = error(dispositivo.get(), &mensaje);
        if (codigo || !valido) {
            throw std::runtime_error(std::string("OIDN: ") + donde + " (" + std::to_string(codigo) +
                                     "): " + (mensaje ? mensaje : "recurso nulo"));
        }
    }

    void pasa_uno(const Recurso& f, const char* nombre) const {
        ejecuta(f.get());
        mira(nombre);
    }

public:
    Limpiador(void* cola, void* planos, size_t bytes, uint32_t ancho, uint32_t alto) {
        if (!cola || !planos || !ancho || !alto || uint64_t(ancho)*alto > bytes / 48)
            throw std::runtime_error("OIDN: hacen falta cuatro planos RGB de 32 bits");
        dispositivo.reset(nuevo(&cola, 1));
        mira("crear dispositivo Metal", bool(dispositivo));
        activa(dispositivo.get());
        mira("abrir");
        memoria.reset(importa(dispositivo.get(), planos));
        mira("compartir búfer", bool(memoria));
        const size_t plano = size_t(ancho) * alto * 12;
        auto imagen = [&](void* f, const char* nombre, size_t indice) {
            pon(f, nombre, memoria.get(), rgb, ancho, alto, plano * indice, 0, 0);
        };
        auto crea = [&](Recurso& f, int calidad) {
            f.reset(filtro(dispositivo.get(), "RT"));
            mira("crear filtro", bool(f));
            entero(f.get(), "quality", calidad);
        };
        auto auxiliar = [&](Recurso& f, const char* nombre, size_t indice) {
            crea(f, 5); // OIDN_QUALITY_BALANCED
            imagen(f.get(), nombre, indice);
            imagen(f.get(), "output", indice);
            prepara(f.get());
            mira(nombre);
        };
        auxiliar(albedo, "albedo", 1);
        auxiliar(normal, "normal", 2);
        crea(luz, 6); // OIDN_QUALITY_HIGH
        imagen(luz.get(), "color", 0);
        imagen(luz.get(), "albedo", 1);
        imagen(luz.get(), "normal", 2);
        imagen(luz.get(), "output", 3);
        marca(luz.get(), "hdr", true);
        marca(luz.get(), "cleanAux", true);
        prepara(luz.get());
        mira("preparar luz");
    }

    void pasa_auxiliares() const {
        pasa_uno(albedo, "limpiar albedo");
        pasa_uno(normal, "limpiar normales");
    }
    void pasa_luz() const { pasa_uno(luz, "limpiar luz"); }
    void pasa() const { pasa_auxiliares(); pasa_luz(); }
};
