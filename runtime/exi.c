























#include "ppc.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

u32 *hw_regs(void);
void pi_raise(u32 bits);
void pi_clear(u32 bits);
u64 host_tb(void);
#define EREG(o) (hw_regs()[(o) >> 2])
enum { PI_INT_EXI = 0x10 };
enum { ST_BUSY = 0x80, ST_UNLOCKED = 0x40, ST_SLEEP = 0x20, ST_ERASEERR = 0x10, ST_PROGERR = 0x08, ST_READY = 0x01 };
#define CARD_SIZE (2u << 20)
#define CARD_ID 0x00000010u
#define BUSY_TICKS 20250u







#define CARD_READ_BPS  (512u * 1024u)
#define CARD_WRITE_BPS (96u * 1024u)
static u64 dma_done[2];
static int dma_time_on = -1;

typedef struct {
    int present, persist;
    FILE *f; char path[1024];
    u8 *mem;
    u32 cmd, pos, addr, prog_n;
    u8 status, irq_switch, prog[128];
    u64 done_at;
    int irq;
} Card;
static Card card[2];
static int gone[2]; static u64 gone_until[2];
static int inited;





static u8 sram[64];



#include "iplfont_data.h"
#define IPLFONT_ANSI 0x1FCF00u
unsigned long long g_iplfont_reads;
static u8 ipl_rom_byte(u32 off) {
    if (off >= IPLFONT_ANSI && off < IPLFONT_ANSI + sizeof iplfont_ansi) return iplfont_ansi[off - IPLFONT_ANSI];
    return 0;
}
static u32 rom_pos;
static u32 ipl_addr, ipl_pos;
static int trace = -1;
static char default_dir[1024] = ".";
unsigned long long g_card_reads, g_card_writes;

static void init(void);

void exi_set_default_dir(const char *vdisc) {
    snprintf(default_dir, sizeof default_dir, "%s/..", vdisc);
    init();
    for (int ch = 0; ch < 2; ch++) if (card[ch].present) EREG(0x6800 + ch * 0x14) |= 0x1000u;
}

static void card_store(Card *c, u32 off, u32 n) {
    if (!c->persist || !c->f) return;
    fseek(c->f, (long)off, SEEK_SET);
    fwrite(c->mem + off, 1, n, c->f);
    fflush(c->f);
}






static void card_csum(const u8 *p, u32 n, u8 *out) {
    u16 sum = 0, inv = 0;
    for (u32 i = 0; i < n; i += 2) { u16 w = (u16)(p[i] << 8 | p[i + 1]); sum += w; inv += (u16)~w; }
    if (sum == 0xFFFF) sum = 0;
    if (inv == 0xFFFF) inv = 0;
    out[0] = sum >> 8; out[1] = sum & 0xFF; out[2] = inv >> 8; out[3] = inv & 0xFF;
}
static void card_format(u8 *m, u64 when) {
    memset(m, 0xFF, CARD_SIZE);
    u8 *h = m;
    memset(h, 0xFF, 0x2000);
    u64 r = when;
    for (int i = 0; i < 8; i++) h[0x0C + i] = (u8)(when >> (56 - 8 * i));
    for (int i = 0; i < 12; i++) {
        r = (r * 0x41C64E6Dull + 0x3039ull) >> 16;
        h[i] = (u8)(0 + (u32)r);
        r = ((r * 0x41C64E6Dull + 0x3039ull) >> 16) & 0x7FFFull;
    }
    memset(h + 0x14, 0, 0x10);
    h[0x22] = 0x00; h[0x23] = (u8)CARD_ID;
    h[0x24] = 0x00; h[0x25] = 0x00;
    card_csum(h, 0x1FC, h + 0x1FC);
    for (int b = 1; b <= 2; b++) {
        u8 *d = m + b * 0x2000;
        d[0x1FFA] = 0; d[0x1FFB] = (u8)(b - 1);
        card_csum(d, 0x1FFC, d + 0x1FFC);
    }
    for (int b = 3; b <= 4; b++) {
        u8 *a = m + b * 0x2000;
        memset(a, 0, 0x2000);
        a[0x05] = (u8)(b - 3);
        u16 nfree = (u16)(CARD_ID * 16 - 5); a[0x06] = nfree >> 8; a[0x07] = nfree & 0xFF;
        a[0x09] = 4;
        card_csum(a + 4, 0x2000 - 4, a);
    }
}
static int card_blank(const u8 *m) {
    for (u32 i = 0; i < 5 * 0x2000; i++) if (m[i] != 0xFF) return 0;
    return 1;
}
static u64 card_now(void) {
    return getenv("REC") || getenv("REPLAY") ? 0x0123456789ull : ((u64)time(NULL) - 946684800ull) * 40500000ull;
}

static void card_open(int slot) {
    Card *c = &card[slot];
    memset(c, 0, sizeof *c);
    c->status = ST_UNLOCKED | ST_READY;
    if (getenv("NOMEMCARD")) return;
    extern int g_rr_mode;
    const char *rep = getenv("REPLAY"), *rec = getenv("REC");
    char snap[1100];
    c->mem = malloc(CARD_SIZE);
    if (!c->mem) return;
    if (rep) {
        snprintf(snap, sizeof snap, "%s.card%c", rep, 'A' + slot);
        FILE *s = fopen(snap, "rb");



        if (!s) {
            const char *sg = strstr(rep, ".rec.seg");
            if (sg && strlen(sg + 8) && strspn(sg + 8, "0123456789") == strlen(sg + 8)) {
                snprintf(snap, sizeof snap, "%.*s.card%c", (int)(sg + 4 - rep), rep, 'A' + slot);
                s = fopen(snap, "rb");
            }
        }
        if (!s) { free(c->mem); c->mem = NULL; return; }
        size_t got = fread(c->mem, 1, CARD_SIZE, s); fclose(s);
        if (got != CARD_SIZE) { free(c->mem); c->mem = NULL; return; }
        c->present = 1;
        fprintf(stderr, "[card] slot %c: replaying with the card image recorded in %s (changes stay in memory)\n", 'A' + slot, snap);
        return;
    }
    const char *env = getenv(slot ? "MEMCARD_B" : "MEMCARD_A");
    if (env) snprintf(c->path, sizeof c->path, "%s", env);
    else if (slot == 0) snprintf(c->path, sizeof c->path, "%s/MemoryCardA.raw", default_dir);
    else { free(c->mem); c->mem = NULL; return; }
    c->f = fopen(c->path, "r+b");
    if (c->f) {
        size_t got = fread(c->mem, 1, CARD_SIZE, c->f);
        if (got != CARD_SIZE) {
            fprintf(stderr, "[card] slot %c: %s is %zu bytes, expected a 2 MB (251-block) card image - card not inserted\n",
                    'A' + slot, c->path, got);
            fclose(c->f); c->f = NULL; free(c->mem); c->mem = NULL; return;
        }
        if (card_blank(c->mem)) {
            card_format(c->mem, card_now());
            fseek(c->f, 0, SEEK_SET); fwrite(c->mem, 1, CARD_SIZE, c->f); fflush(c->f);
            fprintf(stderr, "[card] slot %c: %s was blank (never formatted) - formatted it, as the GameCube menu would\n", 'A' + slot, c->path);
        } else
        fprintf(stderr, "[card] slot %c: %s (2 MB, 251 blocks)\n", 'A' + slot, c->path);
    } else {
        card_format(c->mem, card_now());
        c->f = fopen(c->path, "w+b");
        if (!c->f) {
            fprintf(stderr, "[card] slot %c: cannot create %s - card not inserted\n", 'A' + slot, c->path);
            free(c->mem); c->mem = NULL; return;
        }
        fwrite(c->mem, 1, CARD_SIZE, c->f); fflush(c->f);
        fprintf(stderr, "[card] slot %c: new formatted card %s (251 free blocks)\n", 'A' + slot, c->path);
    }
    c->present = 1; c->persist = 1;
    if (rec) {
        snprintf(snap, sizeof snap, "%s.card%c", rec, 'A' + slot);
        FILE *s = fopen(snap, "wb");
        if (s) { fwrite(c->mem, 1, CARD_SIZE, s); fclose(s); }
    }
}





void exi_card_snapshot(const char *rec) {
    if (!rec || !*rec) return;
    for (int i = 0; i < 2; i++) {
        if (!card[i].present || !card[i].mem) continue;
        char snap[1100]; snprintf(snap, sizeof snap, "%s.card%c", rec, 'A' + i);
        FILE *s = fopen(snap, "wb");
        if (s) { fwrite(card[i].mem, 1, CARD_SIZE, s); fclose(s); }
    }
}



void exi_card_test_poke(unsigned field) {
    if (!card[0].present || !card[0].mem) return;
    for (int i = 0; i < 16; i++) card[0].mem[CARD_SIZE - 16 + i] = (unsigned char)(field >> (8 * (i & 3)));
    if (card[0].persist && card[0].f) {
        fseek(card[0].f, CARD_SIZE - 16, SEEK_SET); fwrite(card[0].mem + CARD_SIZE - 16, 1, 16, card[0].f); fflush(card[0].f); }
    fprintf(stderr, "[card] test: slot A changed in memory (VI field %u stamped at its end)\n", field);
}
static void init(void) {
    if (inited) return;
    inited = 1;
    memset(sram, 0, sizeof sram);
    sram[0x3A] = sram[0x3B] = 0xFF;



    { const char *m = getenv("SOUND_MODE");
      sram[0x13] = (m && !strcmp(m, "mono")) ? 0x00 : 0x04; }
    { u16 sum = 0, inv = 0;
      for (int o = 0x0C; o < 0x14; o += 2) { u16 w = (u16)(sram[o] << 8 | sram[o + 1]); sum += w; inv += (u16)~w; }
      sram[0] = sum >> 8; sram[1] = sum & 0xFF; sram[2] = inv >> 8; sram[3] = inv & 0xFF; }
    card_open(0);
    card_open(1);
}

static u8 card_xfer(Card *c, u8 in) {
    u8 out = 0xFF;
    if (c->pos == 0) {
        c->cmd = in; c->addr = 0; c->prog_n = 0;
        if (in == 0x89) c->status &= (u8)~(ST_ERASEERR | ST_PROGERR);
        if (in == 0x87) c->status &= (u8)~ST_SLEEP;
        if (in == 0x88) c->status |= ST_SLEEP;
    } else {
        u32 p = c->pos;
        switch (c->cmd) {
        case 0x00: if (p >= 2) out = (u8)(CARD_ID >> (24 - ((p - 2) & 3) * 8)); break;
        case 0x83: out = c->status; break;
        case 0x85: out = p == 1 ? 0x80 : (u8)(0x0000C221u >> (24 - ((p - 2) & 3) * 8)); break;
        case 0x81: if (p == 1) c->irq_switch = in; break;
        case 0x52: case 0xF2:
            if (p == 1) c->addr = (u32)in << 17;
            else if (p == 2) c->addr |= (u32)in << 9;
            else if (p == 3) c->addr |= (u32)(in & 3) << 7;
            else if (p == 4) c->addr |= in & 0x7F;
            if (c->cmd == 0x52 && p > 1) {
                out = c->mem[c->addr & (CARD_SIZE - 1)];
                if (p >= 9) { c->addr = (c->addr & ~0x1FFu) | ((c->addr + 1) & 0x1FF); g_card_reads++; }
            }
            if (c->cmd == 0xF2 && p >= 5) { c->prog[(p - 5) & 127] = in; if (c->prog_n < 128) c->prog_n++; }
            break;
        case 0xF1:
            if (p == 1) c->addr = (u32)in << 17;
            else if (p == 2) c->addr |= (u32)in << 9;
            break;
        default: break;
        }
    }
    c->pos++;
    return out;
}

static void card_busy(Card *c) {
    c->status = (u8)((c->status | ST_BUSY) & ~ST_READY);
    c->done_at = host_tb() + BUSY_TICKS;
}

static void card_deselect(Card *c) {
    { extern void bb_card(u32 cmd, u32 page) __attribute__((weak));
      if (!bb_card) {} else if ((c->cmd == 0x52 && c->pos > 4) || (c->cmd == 0xF2 && c->pos >= 5)) bb_card(c->cmd, c->addr & ~0x1FFu);
      else if ((c->cmd == 0xF1 || c->cmd == 0xF4) && c->pos > 2) bb_card(c->cmd, c->cmd == 0xF1 ? c->addr & ~0x1FFFu : 0); }
    if (c->cmd == 0xF1 && c->pos > 2) {
        u32 a = c->addr & (CARD_SIZE - 1) & ~0x1FFFu;
        memset(c->mem + a, 0xFF, 0x2000);
        card_store(c, a, 0x2000);
        g_card_writes++;
        card_busy(c);
    } else if (c->cmd == 0xF4 && c->pos > 2) {
        memset(c->mem, 0xFF, CARD_SIZE);
        card_store(c, 0, CARD_SIZE);
        card_busy(c);
    } else if (c->cmd == 0xF2 && c->pos >= 5) {
        u32 a = c->addr & (CARD_SIZE - 1), lo = a, hi = a;
        for (u32 i = 0; i < c->prog_n; i++) {
            u32 at = (a & ~0x7Fu) | ((a + i) & 0x7F);
            c->mem[at] = c->prog[i];
            if (at < lo) lo = at;
            if (at > hi) hi = at;
        }
        card_store(c, lo, hi - lo + 1);
        g_card_writes++;
        card_busy(c);
    }
    c->pos = 0;
}

static void exi_update_irq(void) {
    int any = 0;
    for (int ch = 0; ch < 3; ch++) {
        u32 s = EREG(0x6800 + ch * 0x14);
        if (((s & 2) && (s & 1)) || ((s & 8) && (s & 4)) || ((s & 0x800) && (s & 0x400))) any = 1;
    }
    if (any) pi_raise(PI_INT_EXI); else pi_clear(PI_INT_EXI);
}

static Card *selected_card(int ch, u32 csr) {
    if (ch > 1 || !(csr & 0x80)) return NULL;
    Card *c = &card[ch];
    return c->present && !gone[ch] ? c : NULL;
}


void exi_tick(void) {
    if (!inited) return;
    for (int i = 0; i < 2; i++) if (dma_done[i] && host_tb() >= dma_done[i]) {
        u32 base = 0x6800 + i * 0x14;
        dma_done[i] = 0;
        EREG(base + 0x0C) &= ~1u;
        EREG(base) |= 8;
        exi_update_irq();
    }
    for (int i = 0; i < 2; i++) if (gone[i] && host_tb() >= gone_until[i]) {
        gone[i] = 0;
        EREG(0x6800 + i * 0x14) |= 0x1000u;
        fprintf(stderr, "[exi] memory card %c inserted again (after loading a save state)\n", 'A' + i);
    }
    for (int i = 0; i < 2; i++) {
        Card *c = &card[i];
        u64 now;
        if (c->done_at && (now = host_tb()) >= c->done_at) {
            { void late_note(int k, u64 now, u64 due, u64 dur); late_note(2, now, c->done_at, BUSY_TICKS); }
            c->done_at = 0;
            c->status = (u8)((c->status & ~ST_BUSY) | ST_READY);
            if (c->irq_switch) { EREG(0x6800 + i * 0x14) |= 2; exi_update_irq(); }
        }
    }
}


void exi_reg_write(u32 off, u32 old) {
    init();
    if (trace < 0) trace = getenv("EXI_TRACE") != NULL;
    int ch = (off - 0x6800) / 0x14;
    u32 base = 0x6800 + ch * 0x14, reg = off - base;
    if (reg == 0x00) {
        u32 w = EREG(off);
        u32 v = (w & ~0x180Au) | (old & 0x080Au & ~(w & 0x080Au));
        if (ch <= 1 && card[ch].present && !gone[ch]) v |= 0x1000u;
        else v &= ~0x1000u;

        EREG(off) = v;
        Card *c = (ch <= 1 && card[ch].present && !gone[ch]) ? &card[ch] : NULL;
        if (trace && ch <= 1 && ((old ^ v) & 0x380)) fprintf(stderr, "[exi] ch%d CSR %08x -> %08x (select %s, cmd %02x pos %u)\n",
                                                          ch, old, v, (v & 0x380) ? "on" : "off", card[ch].cmd, card[ch].pos);
        if (c && (old & 0x80) && !(v & 0x80)) card_deselect(c);
        if (c && !(old & 0x80) && (v & 0x80)) c->pos = 0;
        if (ch == 0 && ((old ^ v) & 0x100)) ipl_pos = 0;
        exi_update_irq();
        return;
    }
    if (reg == 0x0C && (EREG(off) & 1) && ch == 0 && (EREG(base) & 0x100)) {
        u32 cr = EREG(off), rw = (cr >> 2) & 3;
        if (!(cr & 2) && ipl_pos == 0 && rw == 1) {
            ipl_addr = EREG(base + 0x10); ipl_pos = 1; rom_pos = ipl_addr >> 6;
        } else if ((ipl_addr & 0x7FFFFF00u) == 0x20000100u) {
            u32 o = (ipl_addr & 0x3F);
            if (cr & 2) {
                u32 mar = EREG(base + 4) & 0x03FFFFE0u, len = EREG(base + 8) & 0x03FFFFE0u;
                for (u32 i = 0; i < len; i++, o++) {
                    if (ipl_addr & 0x80000000u) sram[o & 63] = (u8)rd8(0x80000000u | (mar + i));
                    else wr8(0x80000000u | (mar + i), sram[o & 63]);
                }
            } else {
                int n = ((cr >> 4) & 3) + 1; u32 d = EREG(base + 0x10), r = 0;
                for (int i = 0; i < n; i++, o++) {
                    if (ipl_addr & 0x80000000u) sram[o & 63] = (u8)(d >> (24 - 8 * i));
                    else r |= (u32)sram[o & 63] << (24 - 8 * i);
                }
                if (!(ipl_addr & 0x80000000u)) EREG(base + 0x10) = r;
            }
            ipl_addr = (ipl_addr & ~0x3Fu) | (o & 0x3F);
        } else if (!(ipl_addr & 0x80000000u) && ipl_addr < 0x20000000u) {
            if (rom_pos >= IPLFONT_ANSI && rom_pos < IPLFONT_ANSI + sizeof iplfont_ansi) { void hwcov_gxfeat(int); hwcov_gxfeat(14); }
            if (rom_pos >= IPLFONT_ANSI && rom_pos < IPLFONT_ANSI + sizeof iplfont_ansi && !g_iplfont_reads++)
                fprintf(stderr, "[exi] the game loads the console's text font (IPL ROM %06x): Sentinel's own font instead (02 #273)\n", rom_pos);
            if (cr & 2) {
                u32 mar = EREG(base + 4) & 0x03FFFFE0u, len = EREG(base + 8) & 0x03FFFFE0u;
                for (u32 i = 0; i < len; i++) wr8(0x80000000u | (mar + i), ipl_rom_byte(rom_pos++));
            } else {
                int n = ((cr >> 4) & 3) + 1; u32 r = 0;
                for (int i = 0; i < n; i++) r |= (u32)ipl_rom_byte(rom_pos++) << (24 - 8 * i);
                EREG(base + 0x10) = r;
            }
        }
        EREG(off) &= ~1u;
        EREG(base) |= 8;
        exi_update_irq();
        return;
    }
    if (reg == 0x0C && (EREG(off) & 1)) {
        u32 cr = EREG(off), csr = EREG(base);
        Card *c = selected_card(ch, csr);
        if (c) {
            int rw = (cr >> 2) & 3;
            if (cr & 2) {
                u32 mar = EREG(base + 4) & 0x03FFFFE0u, len = EREG(base + 8) & 0x03FFFFE0u;
                if (trace) fprintf(stderr, "[exi] ch%d DMA %s %u bytes at %08x, pos %u (cmd %02x addr %06x)\n", ch,
                                   rw == 0 ? "read" : "write", len, mar, c->pos, c->cmd, c->addr);
                for (u32 i = 0; i < len; i++) {
                    u8 in = rw == 1 ? (u8)rd8(0x80000000u | (mar + i)) : 0;
                    u8 out = card_xfer(c, in);
                    if (rw != 1) wr8(0x80000000u | (mar + i), out);
                }
                if (dma_time_on < 0) dma_time_on = !getenv("CARD_DMA_TIME") || atoi(getenv("CARD_DMA_TIME"));
                if (dma_time_on && len) {
                    u64 bps = rw == 1 ? CARD_WRITE_BPS : CARD_READ_BPS;
                    dma_done[ch] = host_tb() + (u64)len * 40500000ull / bps;
                    return;
                }
            } else {
                int n = ((cr >> 4) & 3) + 1;
                u32 d = EREG(base + 0x10), r = 0, p0 = c->pos;
                for (int i = 0; i < n; i++) r |= (u32)card_xfer(c, (u8)(d >> (24 - 8 * i))) << (24 - 8 * i);
                if (rw != 1) EREG(base + 0x10) = r;
                if (trace) fprintf(stderr, "[exi] ch%d imm %s %d bytes at pos %u: out %08x in %08x (cmd %02x)\n", ch,
                                   rw == 0 ? "read" : rw == 1 ? "write" : "rw", n, p0, d, r, c->cmd);
            }
        }
        EREG(off) &= ~1u;
        EREG(base) |= 8;
        exi_update_irq();
    }
}

void exi_stats(void) {
    if (card[0].present || card[1].present)
        fprintf(stderr, "[stats] memory card: %llu bytes read, %llu erase/program operations\n", g_card_reads, g_card_writes);
}







const unsigned char *exi_card_image(unsigned *n) {
    if (!card[0].present || !card[0].persist || !card[0].mem) return NULL;
    *n = CARD_SIZE; return card[0].mem;
}

int exi_card_restore(const unsigned char *img, unsigned n) {
    Card *c = &card[0];
    if (!c->present || !c->persist || !c->mem || !c->f || n != CARD_SIZE || !memcmp(c->mem, img, CARD_SIZE)) return 0;
    memcpy(c->mem, img, CARD_SIZE);
    fseek(c->f, 0, SEEK_SET); fwrite(c->mem, 1, CARD_SIZE, c->f); fflush(c->f);
    return 1;
}

const char *exi_card_path(void) { return card[0].present && card[0].persist && card[0].f ? card[0].path : ""; }


int exi_state_busy(void) {
    static int ta = -1, tb; extern unsigned g_vi_fields __attribute__((weak));
    if (ta < 0) { const char *e = getenv("STATE_CARD_BUSY_TEST"); ta = 0; tb = 0; if (e) sscanf(e, "%d:%d", &ta, &tb); }
    if (tb && &g_vi_fields && g_vi_fields >= (unsigned)ta && g_vi_fields < (unsigned)tb) return 1;
    return card[0].done_at || card[1].done_at || card[0].irq || card[1].irq || dma_done[0] || dma_done[1]; }
void exi_state_save(StBuf *b) {
    SB_VAR(b, sram); SB_VAR(b, ipl_addr); SB_VAR(b, ipl_pos); SB_VAR(b, rom_pos);
    for (int i = 0; i < 2; i++) {
        Card *k = &card[i];
        struct { u32 cmd, pos, addr, prog_n; u8 status, irq_switch, prog[128]; u64 done_at; int irq; } t =
            {k->cmd, k->pos, k->addr, k->prog_n, k->status, k->irq_switch, {0}, k->done_at, k->irq};
        memcpy(t.prog, k->prog, 128);
        sb_put(b, i ? "card1" : "card0", &t, sizeof t);
    }
}
void exi_state_load(StRead *r) {
    SR_VAR(r, sram); SR_VAR(r, ipl_addr); SR_VAR(r, ipl_pos); rom_pos = 0; SR_VAR(r, rom_pos);
    for (int i = 0; i < 2; i++) {
        Card *k = &card[i];
        struct { u32 cmd, pos, addr, prog_n; u8 status, irq_switch, prog[128]; u64 done_at; int irq; } t;
        if (!sr_get(r, i ? "card1" : "card0", &t, sizeof t)) continue;
        k->cmd = t.cmd; k->pos = t.pos; k->addr = t.addr; k->prog_n = t.prog_n; k->status = t.status;
        k->irq_switch = t.irq_switch; memcpy(k->prog, t.prog, 128); k->done_at = t.done_at; k->irq = t.irq;
    }
    dma_done[0] = dma_done[1] = 0;




    for (int i = 0; i < 2; i++) {
        if (!card[i].present) EREG(0x6800 + i * 0x14) &= ~0x1000u;
    }
}



void exi_state_reinsert(void) {
    for (int i = 0; i < 2; i++) {
        if (!card[i].present) continue;
        card[i].done_at = 0; card[i].irq = 0; card[i].pos = 0; dma_done[i] = 0;
        u32 *csr = &EREG(0x6800 + i * 0x14);
        *csr = (*csr & ~0x1000u) | 0x800u;
        gone[i] = 1; gone_until[i] = host_tb() + 20250000ull;
        fprintf(stderr, "[exi] memory card %c taken out for a moment (a save state was loaded: the game reads the card again)\n", 'A' + i);
    }
    exi_update_irq();
}
