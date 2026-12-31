/*
 * Random frame stream (valid, corrupted, truncated, header-heavy) into the
 * parser. Meant to run under ASan/UBSan, see run_sanitizers.py.
 *
 * Usage: fuzz_parser [seed [frames]]   (defaults 0x1021 and 1000000)
 */
#include "protocol/parser.h"
#include "lib/crc16.h"
#include <stdio.h>
#include <stdlib.h>

static uint32_t s = 0x1021U;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }

int main(int argc, char **argv)
{
    const uint32_t seed = (argc > 1) ? (uint32_t)strtoul(argv[1], NULL, 0) : 0x1021U;
    const long frames = (argc > 2) ? strtol(argv[2], NULL, 0) : 1000000L;

    /* Exact-size heap objects so ASan sees any access past them. */
    PacketParser *p = malloc(sizeof *p);
    ProtocolPacket *out = malloc(sizeof *out);
    uint32_t now = 0xFFFF0000U;
    unsigned long bytes = 0, good = 0;

    s = (seed != 0U) ? seed : 1U; /* xorshift cannot start at 0 */
    printf("fuzz: seed 0x%X, %ld frames\n", (unsigned)s, frames);
    parser_init(p, 20U);
    for (long n = 0; n < frames; n++) {
        uint8_t f[40];
        uint32_t len = rnd() % 33U, size = len + 6U;
        uint16_t crc;
        f[0] = 0xAA; f[1] = 0x55; f[2] = (uint8_t)len; f[3] = (uint8_t)rnd();
        for (uint32_t i = 0; i < len; i++) f[4 + i] = (uint8_t)rnd();
        crc = crc16_ccitt(&f[2], len + 2U);
        f[4 + len] = (uint8_t)crc; f[5 + len] = (uint8_t)(crc >> 8);
        switch (rnd() % 5U) {
        case 0: f[rnd() % size] = (uint8_t)rnd(); break;                 /* corrupt */
        case 1: size = rnd() % size; break;                              /* truncate */
        case 2: for (uint32_t i = 0; i < size; i++) f[i] = (uint8_t)((rnd() & 1U) ? 0xAA : rnd()); break;
        default: break;
        }
        for (uint32_t i = 0; i < size; i++, bytes++) {
            now += (rnd() % 200U == 0U) ? rnd() % 60U : 1U;
            if (rnd() % 500U == 0U) (void)parser_check_timeout(p, now);
            if (parser_feed_byte(p, f[i], now, out)) {
                good++;
                if (out->length > PROTOCOL_MAX_PAYLOAD) abort();
            }
        }
    }
    printf("fuzz: %lu bytes, %lu packets accepted, no sanitizer report\n", bytes, good);
    free(p); free(out);
    return 0;
}
