// Variante _fotos de los tres programas que lanzan rayos. Los nueve índices
// coinciden con las ramas de nativa() en materiales/texturas.glsl.
#pragma once
class Texturas {
    id<MTLTexture> vistas[9]{};
    id<MTLSamplerState> filtros[9]{};

    static MTLSamplerAddressMode borde(uint32_t modo) {
        switch (modo & 3u) {
            case 1: return MTLSamplerAddressModeClampToEdge;
            case 2: return MTLSamplerAddressModeMirrorRepeat;
            default: return MTLSamplerAddressModeRepeat;
        }
    }

public:
    Texturas(id<MTLDevice> gpu, const Escena& e, Bufer datos) {
        if (!(e.cab.opciones & 1024u)) return;
        if (e.fotos.empty() || e.fotos.size() > 9) falla("Faltan grupos de texturas");
        const auto* origen = static_cast<const uint8_t*>(datos.contents);
        for (size_t i = 0; i < e.fotos.size(); ++i) {
            const auto& l = e.fotos[i];
            PiramideMetal piramide(l);
            auto d = [MTLTextureDescriptor new];
            d.textureType = MTLTextureType2DArray;
            d.width = l.ancho;
            d.height = l.alto;
            d.arrayLength = l.capas;
            d.mipmapLevelCount = piramide.cantidad;
            d.storageMode = MTLStorageModeShared;
            d.usage = MTLTextureUsageShaderRead;
            if (l.formato == 16) {
                // G y B de glTF viajan como R y G en la imagen RG8.
                d.pixelFormat = MTLPixelFormatRG8Unorm;
                d.swizzle = MTLTextureSwizzleChannelsMake(MTLTextureSwizzleZero, MTLTextureSwizzleRed,
                                                          MTLTextureSwizzleGreen, MTLTextureSwizzleOne);
            } else {
                d.pixelFormat = l.formato == 43 ? MTLPixelFormatRGBA8Unorm_sRGB : MTLPixelFormatRGBA8Unorm;
            }
            vistas[i] = [gpu newTextureWithDescriptor:d];
            if (!vistas[i]) falla("No se pudo crear la textura de Metal");
            for (uint32_t k = 0; k < l.capas; ++k) {
                const auto* capa = origen + inicio_capa(l, origen, k);
                for (uint32_t j = 0; j < piramide.cantidad; ++j) {
                    auto nivel = piramide.niveles[j];
                    [vistas[i] replaceRegion:MTLRegionMake2D(0, 0, nivel.ancho, nivel.alto)
                        mipmapLevel:j slice:k withBytes:capa + nivel.desde
                        bytesPerRow:nivel.fila bytesPerImage:0];
                }
            }
            auto s = [MTLSamplerDescriptor new];
            s.minFilter = MTLSamplerMinMagFilterLinear;
            s.magFilter = MTLSamplerMinMagFilterLinear;
            s.mipFilter = MTLSamplerMipFilterLinear;
            s.lodMaxClamp = float(piramide.cantidad - 1);
            s.sAddressMode = borde(l.bordes);
            s.tAddressMode = borde(l.bordes >> 2);
            filtros[i] = [gpu newSamplerStateWithDescriptor:s];
            if (!filtros[i]) falla("No se pudo crear el muestreador de Metal");
        }
    }

    void vincula(id<MTLComputeCommandEncoder> cod) const {
        if (!vistas[0]) return;
        for (NSUInteger i = 0; i < 9; ++i) {
            // Como en banco() de fotografias.blood, se completan los enlaces
            // sin uso con la primera vista válida.
            NSUInteger k = vistas[i] ? i : 0;
            [cod setTexture:vistas[k] atIndex:i];
            [cod setSamplerState:filtros[k] atIndex:i];
        }
    }
};
