#include "pfm.hpp"
#include <cassert>
#include <limits>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    float v[] = {1,2,3,4,5,6};
    auto escribe = [&](int n) {
        std::ofstream f(argv[1], std::ios::binary);
        f << "PF\n1 2\n-1.0\n";
        f.write(reinterpret_cast<const char*>(v), n*sizeof(float));
    };
    float rgb[6];
    escribe(6);
    lee_pfm(argv[1], 1, 2, rgb);
    for (int i = 0; i < 6; ++i) assert(rgb[i] == v[(i+3)%6]);
    auto rechaza = [&](unsigned w, unsigned h) {
        try { lee_pfm(argv[1], w, h, rgb); }
        catch (const std::runtime_error&) { return; }
        throw std::runtime_error("Se aceptó un PFM incorrecto");
    };
    rechaza(2,1);
    escribe(5);
    rechaza(1,2);
    v[4] = std::numeric_limits<float>::infinity();
    escribe(6);
    rechaza(1,2);
}
