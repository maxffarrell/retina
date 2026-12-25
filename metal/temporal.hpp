// Ventana de estabilización de motor/estabiliza.blood. Las referencias Metal
// viven hasta que termina el último comando que lee sus direcciones GPU.
#pragma once

class Temporal {
    id<MTLCommandQueue> cola;
    NSString* ruta;
    PlanTemporal plan;
    Programa mueve = nil, estabiliza = nil;
    uint32_t opciones = 0, detalle = 0;
    bool blender = false;
    Bufer huecos[9]{}, mapas[9]{};
    struct Estado {
        uint64_t fotograma = UINT64_MAX;
        uint32_t ancho = 0, alto = 0, trozos = 0, fases = 0;
        float obturador = 0;
        OpticaTemporal optica{};
        float piso = 0;
    };
    Estado estado[9]{};

    void prepara(const Escena& e) {
        if (mueve && opciones == e.cab.opciones && detalle == e.revelado.detalle &&
            blender == bool(e.cab.blender)) return;
        opciones = e.cab.opciones;
        detalle = e.revelado.detalle;
        blender = e.cab.blender;
        mueve = carga(cola.device, ruta, blender ? @"movimiento_luces.metallib" : @"movimiento.metallib",
                      &e, true);
        estabiliza = carga(cola.device, ruta, @"estabiliza.metallib", &e, false, true);
    }

    static void despacha(id<MTLComputeCommandEncoder> cod, Programa programa, const Estado& f) {
        NSUInteger x = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup);
        NSUInteger y = std::min<NSUInteger>(8, programa.maxTotalThreadsPerThreadgroup / x);
        [cod dispatchThreads:MTLSizeMake(f.ancho, f.alto, 1) threadsPerThreadgroup:MTLSizeMake(x, y, 1)];
        [cod endEncoding];
    }

    void pasa(Bufer planos, uint32_t h, uint32_t modo, uint32_t radio = 0, float piso = 0) {
        const auto& f = estado[h];
        auto ventana = plan.ventana(f.fotograma, radio);
        ParametrosEstables p{};
        p.planos = planos.gpuAddress;
        p.ancho = f.ancho;
        p.alto = f.alto;
        p.modo = modo;
        p.radio = int32_t(radio);
        p.piso = piso;
        p.lente = f.optica.lente;
        p.enfoque = f.optica.enfoque;
        p.trozos = f.trozos * f.fases;
        p.fases = f.fases;
        p.tramo = f.obturador / p.trozos;
        p.mapa = mapas[h].gpuAddress;
        Orden orden = [cola commandBuffer];
        auto cod = [orden computeCommandEncoder];
        if (!cod) falla("No se pudo abrir el codificador de estabilización");
        [cod setComputePipelineState:estabiliza];
        [cod useResource:planos usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        if (mapas[h]) [cod useResource:mapas[h] usage:MTLResourceUsageRead];
        for (size_t i = 0; i < ventana.size(); ++i) {
            int k = ventana[i];
            if (k < 0) continue;
            if (estado[k].ancho != f.ancho || estado[k].alto != f.alto)
                falla("Resoluciones incompatibles entre fotogramas");
            p.hueco[i] = huecos[k].gpuAddress;
            [cod useResource:huecos[k] usage:MTLResourceUsageRead | MTLResourceUsageWrite];
        }
        [cod setBytes:&p length:sizeof p atIndex:0];
        despacha(cod, estabiliza, f);
        ejecuta(orden);
    }

public:
    Temporal(id<MTLCommandQueue> cola_, NSString* ruta_, uint32_t radio, uint32_t previos)
        : cola(cola_), ruta(ruta_), plan(radio, previos) {}

    void inicia(const Escena& e, Bufer datos, uint32_t fases, Bufer mapa) {
        prepara(e);
        uint32_t n = e.revelado.fotograma, h = plan.indice(n);
        auto& f = estado[h];
        auto tam = plan.bytes(e.ancho, e.alto);
        if (!huecos[h] || huecos[h].length != tam) huecos[h] = reserva(cola.device, tam);
        f = {n, e.ancho, e.alto, e.trozos, fases, e.obturador, OpticaTemporal::de(datos.contents, e.alto)};
        mapas[h] = mapa;
    }

    void* pasos(const Escena& e) {
        auto h = plan.indice(e.revelado.fotograma);
        if (estado[h].fotograma != e.revelado.fotograma) falla("Falta la guía del crudo");
        return static_cast<char*>(huecos[h].contents) + size_t(e.ancho) * e.alto * 8;
    }

    // Las dos posturas ya llevan el desplazamiento de la cámara a cada lado
    // del corte. Solo se leen los vértices, las transformaciones y las cámaras.
    void movimiento(const Escena& e, Bufer datos, Acel escena, NSArray<Acel>* mallas,
                    const Texturas& fotos, const std::string& anterior, const std::string& siguiente,
                    uint32_t fases = 1, Bufer mapa = nil, bool fuera = false) {
        if (!plan.radio) return;
        if ((fases != 1 && fases != 2 && fases != 4) || e.trozos > UINT32_MAX / fases ||
            (fuera && !mapa)) falla("Fases de movimiento no válidas");
        inicia(e, datos, fases, mapa);
        uint32_t h = plan.indice(e.revelado.fotograma);
        auto& f = estado[h];
        Bufer posturas = reserva(cola.device, 128 + 128 * e.objetos.size());
        Bufer vecinas[2]{};
        for (unsigned lado = 0; lado < 2; ++lado) {
            const auto& nombre = lado ? siguiente : anterior;
            if (nombre.empty()) {
                postura_temporal(posturas.contents, lado, e, datos.contents, e, datos.contents, datos.gpuAddress);
            } else {
                Bufer b = lee(cola.device, nombre);
                auto otra = analiza(b.contents, b.length);
                dobla(cola, ruta, otra, b);
                postura_temporal(posturas.contents, lado, e, datos.contents, otra, b.contents, b.gpuAddress);
                vecinas[lado] = b;
            }
        }
        ParametrosMovimiento p{datos.gpuAddress + 64, posturas.gpuAddress, huecos[h].gpuAddress,
                               e.cab.n_objetos, fuera ? 1u : fases, mapa.gpuAddress};
        Orden orden = [cola commandBuffer];
        auto cod = [orden computeCommandEncoder];
        if (!cod) falla("No se pudo abrir el codificador de movimiento");
        [cod setComputePipelineState:mueve];
        fotos.vincula(cod);
        [cod setBytes:&p length:sizeof p atIndex:0];
        [cod setAccelerationStructure:escena atBufferIndex:1];
        for (Acel malla in mallas) [cod useResource:malla usage:MTLResourceUsageRead];
        for (Bufer b : {datos, posturas, vecinas[0], vecinas[1], mapa})
            if (b) [cod useResource:b usage:MTLResourceUsageRead];
        [cod useResource:huecos[h] usage:MTLResourceUsageWrite];
        despacha(cod, mueve, f);
        ejecuta(orden);
    }

    template<class Filtro>
    void guarda(const Escena& e, Bufer planos, Filtro& limpia, Bufer datos = nil) {
        if (!plan.radio) return;
        uint32_t n = e.revelado.fotograma, h = plan.indice(n);
        if (estado[h].fotograma != n) falla("Falta el movimiento del fotograma");
        if (datos) estado[h].optica = OpticaTemporal::de(datos.contents, e.alto);
        estado[h].piso = .05f / std::exp2(e.revelado.exposicion);
        plan.registra(n, e.toma);
        if (plan.previos) {
            pasa(planos, h, 2);
            limpia.pasa_auxiliares();
            pasa(planos, h, 5);
        } else {
            limpia.pasa();
            pasa(planos, h, 0);
        }
    }

    template<class Filtro>
    void junta(const Escena& centro, Bufer planos, Filtro& limpia) {
        if (!plan.radio) return;
        prepara(centro);
        uint32_t n = centro.revelado.fotograma;
        if (plan.previos) {
            for (int k : plan.ventana(n, plan.radio)) {
                if (k < 0 || plan.limpio(k)) continue;
                pasa(planos, k, 3, plan.previos, estado[k].piso);
                limpia.pasa_luz();
                pasa(planos, k, 4);
                plan.marca(k);
            }
        }
        pasa(planos, plan.indice(n), plan.previos ? 6 : 1, plan.radio,
             .05f / std::exp2(centro.revelado.exposicion));
    }
};
