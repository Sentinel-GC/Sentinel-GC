




#include <string.h>

typedef unsigned char u8;
typedef unsigned int u32;

static u32 rd4(const u8 *p) { u32 v; memcpy(&v, p, 4); return v; }
static u8 *put_len(u8 *o, unsigned long n) { while (n >= 255) { *o++ = 255; n -= 255; } *o++ = (u8)n; return o; }

#define HBITS 16


unsigned long sz_pack_tab(const u8 *in, unsigned long n, u8 *out, u32 *tab) {
    memset(tab, 0, sizeof(u32) << HBITS);
    u8 *o = out;
    unsigned long ip = 0, anchor = 0;
    while (n >= 12 && ip + 12 <= n) {
        u32 v = rd4(in + ip), h = (v * 2654435761u) >> (32 - HBITS);
        unsigned long ref = tab[h]; tab[h] = (u32)ip + 1;
        if (ref && ip - (ref - 1) <= 65535 && rd4(in + ref - 1) == v) {
            ref--;
            unsigned long ml = 4;
            while (ip + ml < n && in[ref + ml] == in[ip + ml]) ml++;
            unsigned long ll = ip - anchor, m4 = ml - 4;
            *o++ = (u8)((ll < 15 ? ll : 15) << 4 | (m4 < 15 ? m4 : 15));
            if (ll >= 15) o = put_len(o, ll - 15);
            memcpy(o, in + anchor, ll); o += ll;
            unsigned off = (unsigned)(ip - ref); *o++ = (u8)off; *o++ = (u8)(off >> 8);
            if (m4 >= 15) o = put_len(o, m4 - 15);
            ip += ml; anchor = ip;
        } else
            ip += 1 + ((ip - anchor) >> 7);
    }
    unsigned long ll = n - anchor;
    *o++ = (u8)((ll < 15 ? ll : 15) << 4);
    if (ll >= 15) o = put_len(o, ll - 15);
    memcpy(o, in + anchor, ll); o += ll;
    return (unsigned long)(o - out);
}
unsigned long sz_pack(const u8 *in, unsigned long n, u8 *out) {
    static u32 tab[1u << HBITS];
    return sz_pack_tab(in, n, out, tab);
}


int sz_unpack(const u8 *in, unsigned long n, u8 *out, unsigned long outn) {
    const u8 *ip = in, *ie = in + n; u8 *op = out, *oe = out + outn;
    while (ip < ie) {
        unsigned t = *ip++;
        unsigned long ll = t >> 4, ml = (t & 15);
        if (ll == 15) { unsigned b; do { if (ip >= ie) return 0; b = *ip++; ll += b; } while (b == 255); }
        if ((unsigned long)(ie - ip) < ll || (unsigned long)(oe - op) < ll) return 0;
        memcpy(op, ip, ll); op += ll; ip += ll;
        if (ip >= ie) break;
        if (ie - ip < 2) return 0;
        unsigned off = ip[0] | ip[1] << 8; ip += 2;
        if (ml == 15) { unsigned b; do { if (ip >= ie) return 0; b = *ip++; ml += b; } while (b == 255); }
        ml += 4;
        if (!off || (unsigned long)(op - out) < off || (unsigned long)(oe - op) < ml) return 0;
        const u8 *r = op - off;
        if (off >= ml) { memcpy(op, r, ml); op += ml; }
        else while (ml--) *op++ = *r++;
    }
    return op == oe;
}
