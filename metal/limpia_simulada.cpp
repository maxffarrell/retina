// Biblioteca de prueba. Comprueba el contrato de memoria y los parámetros
// del limpiador sin instalar OIDN ni simular el cálculo de la red.
#include <cassert>
#include <cstddef>
#include <cstdlib>
#include <cstring>

namespace {
struct Filtro {
    int orden, calidad, imagenes;
    bool hdr, auxiliares, listo;
};
int filtros, paso, codigo;
void* cola;
float* datos;
constexpr size_t plano = 7 * 5 * 3;
bool igual(const char* a, const char* b) { return std::strcmp(a, b) == 0; }
bool fallo(const char* tipo) {
    const char* valor = std::getenv("FALLO_OIDN");
    if (!valor || !igual(valor, tipo)) return false;
    codigo = 2;
    return true;
}
}

extern "C" {
void* oidnNewMetalDevice(void* const* colas, int n) {
    assert(n == 1 && *colas && !cola && !datos && !filtros);
    paso = 0;
    return cola = fallo("dispositivo") ? nullptr : *colas;
}
int oidnGetDeviceError(void* d, const char** mensaje) {
    assert(d == cola);
    int resultado = codigo;
    if (codigo) *mensaje = "fallo previsto";
    codigo = 0;
    return resultado;
}
void oidnCommitDevice(void* d) { assert(d == cola); }
void oidnReleaseDevice(void* d) {
    assert(d == cola && !datos && !filtros);
    cola = nullptr;
}
void* oidnNewSharedBufferFromMetal(void* d, void* b) {
    assert(d == cola && b);
    return datos = fallo("memoria") ? nullptr : static_cast<float*>(b);
}
void oidnReleaseBuffer(void* b) {
    assert(!filtros && b == datos && cola);
    datos = nullptr;
}
void* oidnNewFilter(void* d, const char* tipo) {
    assert(d == cola && datos && igual(tipo, "RT"));
    if (filtros == 1 && fallo("filtro")) return nullptr;
    return new Filtro{++filtros, 0, 0, false, false, false};
}
void oidnSetFilterInt(void* f, const char* nombre, int valor) {
    assert(igual(nombre, "quality"));
    static_cast<Filtro*>(f)->calidad = valor;
}
void oidnSetFilterBool(void* f, const char* nombre, bool valor) {
    auto& a = *static_cast<Filtro*>(f);
    assert(a.orden == 3 && valor);
    if (igual(nombre, "hdr")) a.hdr = true;
    else { assert(igual(nombre, "cleanAux")); a.auxiliares = true; }
}
void oidnSetFilterImage(void* f, const char* nombre, void* b, int formato, size_t w,
                        size_t h, size_t inicio, size_t pixel, size_t fila) {
    auto& a = *static_cast<Filtro*>(f);
    assert(b == datos && formato == 3 && w == 7 && h == 5 && !pixel && !fila);
    const char* nombres[] = {"color", "albedo", "normal", "output"};
    int i = 0;
    while (i < 4 && !igual(nombre, nombres[i])) ++i;
    assert(i < 4 && (a.orden == 3 || i == a.orden || i == 3));
    assert(inicio == size_t(i == 3 ? a.orden : i) * plano * sizeof(float));
    a.imagenes |= 1 << i;
}
void oidnCommitFilter(void* f) {
    auto& a = *static_cast<Filtro*>(f);
    if (a.orden == 3) assert(a.imagenes == 15 && a.hdr && a.auxiliares && a.calidad == 6);
    else assert(a.imagenes == (8 | (1 << a.orden)) && a.calidad == 5);
    a.listo = !fallo("preparar");
}
void oidnExecuteFilter(void* f) {
    auto& a = *static_cast<Filtro*>(f);
    assert(a.listo && a.orden == paso + 1);
    if (fallo("ejecutar")) return;
    datos[a.orden * plano] += 1;
    paso = (paso + 1) % 3;
}
void oidnReleaseFilter(void* f) {
    assert(cola && datos && static_cast<Filtro*>(f)->orden == filtros);
    --filtros;
    delete static_cast<Filtro*>(f);
}
}
