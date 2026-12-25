
/* Geldreich's bc7enc (tools/bc7enc/, MIT / public domain - LICENSE). Kept to one 4x4 block per call. */
#include "bc7enc.h"
#include "bc7decomp.h"
extern "C" {
void sentinel_bc7_init(void) { bc7enc_compress_block_init(); }

void sentinel_bc7_block(unsigned char *out, const unsigned char *rgba, int quality) {
    bc7enc_compress_block_params p;
    bc7enc_compress_block_params_init(&p);
    bc7enc_compress_block_params_init_perceptual_weights(&p);
    p.m_uber_level = quality < 0 ? 0 : quality > 4 ? 4 : (unsigned)quality;
    p.m_max_partitions = quality >= 2 ? BC7ENC_MAX_PARTITIONS : 16;
    bc7enc_compress_block(out, rgba, &p);
}

int sentinel_bc7_unpack(const unsigned char *block, unsigned char *rgba) { return bc7decomp::unpack_bc7(block, (bc7decomp::color_rgba *)rgba) ? 1 : 0; }
}
