# Nintendo's JSystem ("Zelda") sound program: what it does (behaviour description, no code)

Purpose of this page: Sentinel's own mixer for this program family is written FROM THIS PAGE. Whoever writes it must
not open `runtime/zelda.c`, `runtime/ax.c` or any Dolphin source. This page states behaviour as FACTS (layouts,
tables, formulas, what is true before and after) - never as the steps of a program. How the engine is organised
(states, queues, helpers, loops, buffer sizes, the order of checks) is the writer's own design. "Sentinel's rule" =
our own choice where the console's behaviour is unknown or the data would be malformed (section 7 lists them).

Games: Mario Kart Double Dash, Super Mario Sunshine, Pikmin 1 / 2, Luigi's Mansion, Animal Crossing, Wind Waker,
Twilight Princess, Four Swords.

All guest values are big-endian. "Word" = 16 bits; a 32-bit value in a block is two words, high first. RAM addresses
are used as the game gives them (through rd16 / wr16). Sound memory (ARAM) is 16 MB (`hw_aram()`); a read that would
leave it gives silence. "clamp16" = limit to -32768..32767. "wrap16" = keep the low 16 bits (signed).

## 1. The versions
Recognised by the CRC-32 of the program's bytes (the standard one, as on the AX page, section 1). A version has a CRC
here once a disc of ours carried it and the engine was checked on that game; the others are described versions no disc
of ours has needed yet - tests start them by their row.

| version | CRC-32 (game checked) | mails | voice release | voice block | sends | a send's 2nd word | cmd 0C / 0D / 02 parameters | placing shift |
|---|---|---|---|---|---|---|---|---|
| S1 | - | SHORT | - | 0x80 words | 4 | the change itself | 2 / 0 / 2 | 16 |
| S2 | - | SHORT | - | 0xC0 | 4 | the goal | 0 / 0 / 2 | 16 |
| S3 | - | SHORT | - | 0xC0 | 6 | the goal | 2 / 0 / 2 | 16 |
| S4 | - | SHORT | - | 0xC0 | 6 | the goal | 1 / 0 / 2 | 16 |
| F1 | - | FULL | per frame | 0xC0 | 6 | the goal | 0 / 0 / 2 | 16 |
| F2 | - | FULL | per 16 voices | 0xC0 | 6 | the goal | 0 / 1 / 2 | 16 |
| F3 | 0x2730FC18 (Mario Kart: Double Dash) | FULL | per 16 voices | 0xC0 | 6 | the goal | 0 / 1 / 2 | 15 |
| F4 | 0x92945BBF (Twilight Princess) | FULL | per 16 voices | 0xC0 | 6 | the goal | 0 / 1 / 4 | 15 |

## 2. Mails
The game sends 32-bit mails; the program answers with mails (`dsp_push(mail, with_interrupt)` in hw.c, ours).
"+i" below = with interrupt.

### 2.1 Start
| situation | the program sends |
|---|---|
| started, FULL | 0xDCD10000 +i, then 0xF3551111 |
| started, SHORT | 0x88881111 |
| started again after it had handed over to another program (2.3) | only 0xDCD10001 +i; nothing of the mixer (set-up data, tables, echo positions, voice flags) is forgotten |

### 2.2 What the game's mails are
A COMMAND is a command word (bit 31 set; bits 24-30 = its number) followed by its parameter words.
Commands take effect in the order they arrive, each exactly once. A command that arrives while frames are being
rendered (2.5), or while the program is HELD (2.5), takes effect as soon as neither is the case.

FULL versions - the game's mails form these groups:
| first mail | then | meaning |
|---|---|---|
| bit 31 clear, low half = N (not 0) | N more mails | one command (its word + N - 1 parameters) |
| bit 31 clear, low half 0 | 1 mail (2 mails with "per frame" release) | a voice release (2.5). Sent while nothing is being rendered: the program stops for good (reported). |
| bit 31 set | - | a control mail (2.3) |

SHORT versions - every mail is a command word or a parameter; the number of parameters follows from the command
number (2.4; unknown numbers: none, reported). While frames are being rendered every mail is a voice release instead.
Command 03 is nothing at all in SHORT versions (not kept, not answered).

A program that has stopped for good ignores every mail.

### 2.3 Control mails (FULL; only the low half matters)
| low half | meaning |
|---|---|
| 0001 | the HOLD ends (waiting commands take effect first); then the next 10 mails describe ANOTHER program and are nothing else: the 4th = its RAM address, the low half of the 5th = its length in bytes. After the 10th: `dsp_swap_ucode(address, length)`; the next start is a "started again" (2.1). |
| 0002 | stop for good, and `dsp_rom_mode()` |
| 0003 | the HOLD ends |
| other | stop for good |

### 2.4 The commands
In the command word: SYNC = bits 16-31, EXTRA = the low half.
DONE = the answer to a command: FULL: 0xDCD10004 +i, then 0xF3550000 + SYNC. SHORT: one mail
0x80000000 + 0x62 + 2 x (bits 8-14 of SYNC).

| cmd | parameters | effect |
|---|---|---|
| 00, 0A, 0B, 0F | - | DONE |
| 01 | 4: voice blocks address, tables address, AFC pairs address, echo units address | SET UP (3.1); number of voices V = EXTRA; DONE |
| 02 | 2 (version table: 4, the last two unused): left output address, right output address | RENDER (2.5): number of frames F = bits 16-23, output volume = EXTRA |
| 03 | - | FULL: DONE. SHORT: see 2.2 |
| 0C | version table; unused | DONE |
| 0D | version table; unused | DONE |
| 0E | 1, unused | DONE |
| 04 - 09, other | | reported; the program stops for good |

### 2.5 Rendering
One frame = 80 samples (2.5 ms at 32 kHz). RENDER makes F frames. What happens for one frame, in time order:
frame start (3.2); the voices 0 .. V-1 whose FLAG is set (section 4), in rising order; FULL only: 0xDCD10004 +i and
0xF355FF00 + the frame's number (from 0); frame end (3.4) at the two output addresses, which are 160 bytes further
for every frame. After the last frame, FULL only: 0xDCD10005 +i, and the program is HELD: no command takes effect
until control mail 0001 or 0003.

FLAGS: one bit per voice, in 16-bit flag words: voice n = flag word n / 16 (whole), bit 15 - (n mod 16).
A voice is not looked at before the game has RELEASED it; rendering waits in front of the first unreleased voice.
At the start of every frame no voice is released.

| version | a release |
|---|---|
| FULL, per 16 voices | 1 mail: flag word number (bits 16-23) = the low half; all voices below ((bits 16-19) + 1) x 16 are released |
| FULL, per frame | 2 mails: flag words 0, 1 = the halves of the first; flag words 2, 3 = the halves of the second; then all voices are released |
| SHORT | any 1 mail: all flags are set and all voices of the frame in progress are released; every such mail is followed - after the rendering it allows - by one `dsp_raise_irq()` |

FULL: RENDER starts rendering at once (frame start, then it waits for the first release - with V = 0 nothing is
waited for). SHORT: RENDER is answered at once with DONE (with SYNC taken as F) and rendering begins with the first
release.

## 3. The mixer
### 3.1 SET UP (command 01)
From the tables address, read once: 256 words RESAMPLING TABLE (64 rows of 4 signed words); at + 0x200 bytes: 256
words = 4 PATTERNS of 64 signed words (the engine keeps its own copy and changes it, 3.2); at + 0x400 bytes, FULL
versions only (SHORT: all 0): 128 signed words PLACING TABLE (a quarter wave). From the AFC address: 16 pairs of
signed words. The voice blocks and the echo units stay in RAM and are read when used.

### 3.2 Thirteen buffers of 80 signed 16-bit samples
Voices and echo units name a buffer by an ID word:

| ID | buffer | ID | buffer |
|---|---|---|---|
| 0D00 | MAIN L | 0E80 | echo feed main L |
| 0D60 | MAIN R | 0EE0 | echo feed main R |
| 0F40 | REAR L | 0C00 | echo feed rear L |
| 0CA0 | REAR R | 0C50 | echo feed rear R |
| 0DC0 | echo feed X0 | 0E20 | echo feed X1 |
| 09A0, 0FA0, 0B00 | SPARE 1, 2, 3 | other | no buffer: whoever names it is skipped |

"ADD at gain g" (here and in 3.3): dest = wrap16(dest + clamp16((sample x g) >> 15)), g unsigned 16-bit.

FRAME START - what happens to the buffers, in time order (the buffers otherwise keep their content from frame to
frame):
1. MAIN L, MAIN R = 0.
2. REAR L, REAR R: each sample = clamp16((sample x 0x6784) >> 15). They fade; they are not cleared.
3. The echo units 0, 1, 2, 3 in turn (3.3): the unit's sends are added, then the unit's feed buffer is REPLACED by
   its delayed signal.
4. echo feed main L: ADD echo feed rear L at gain 0x7FFF; and its samples 0..39 ADD echo feed rear R's samples
   40..79 at gain 0xB820.
   echo feed main R: ADD echo feed rear L at gain 0xB820; and its samples 0..39 ADD echo feed rear R's samples
   40..79 at gain 0x7FFF.
5. echo feed rear L, echo feed rear R = 0.
6. Patterns 2 and 3 change (below).

Patterns 2 and 3 (32-bit arithmetic; "hi" = the high 16 bits):
- Pattern 2, p[0..63], in pairs i = 0, 2, 4 ..: new p[i] = hi(a x b - old p[i] x 65536) and
  new p[i+1] = hi(2 x (b x old p[i] + old p[i+1] x 65536)), where a, b = the OLD values of the two places in front
  of the pair (for i = 0: old p[62], old p[63]).
- Pattern 3, q[0..63], from the old a = q[62], b = q[63]: s = wrap16(q[0] + hi(a x b + a x 65536 + b)), then
  s = (s AND 0x1FF) OR 0x2000; new q[i] = wrap16(b + (i + 1) x s).

### 3.3 Echo: four delay units
At the echo units address (0 = no echo): four units of 16 words.

| word | field |
|---|---|
| 0 | 0 = unit off. Bit 0: the sends hear the filtered signal. Bit 1: the feed buffer gets one more filtering. |
| 1 | ring length in frames |
| 2-3 | RAM address of the ring (80 words per frame) |
| 4, 5 | send A: buffer ID (0 = none), gain |
| 6, 7 | send B: buffer ID (0 = none), gain |
| 8-15 | eight filter taps t[0..7] (signed) |

Unit 0 belongs to echo feed X0, unit 1 to X1, unit 2 to echo feed main L, unit 3 to echo feed main R. Per unit the
engine remembers a ring position P (a frame number; 0 at first) and the last 8 samples it read from the ring (0 at
first).

At frame start, a unit that is on reads ring frame P. Let x[-8..-1] = the last 8 samples read the frame before and
x[0..79] = the frame just read. Define, for i = 0..79:
- d[i] = x[i - 8] (the ring's signal, 8 samples late);
- f[i] = clamp16((sum over j = 0..7 of t[j] x x[i - 8 + j]) >> 15);
- g[i] = clamp16((sum over j = 0..7 of t[j] x F[i + j]) >> 15), where F[k] = f[k] for k < 80 when bit 0 is set,
  = d[k] for k < 80 when bit 0 is clear, and = x[k - 8] for k = 80..87.

| bit 0 | bit 1 | the sends ADD (at their gains) | the unit's feed buffer becomes |
|---|---|---|---|
| 0 | 0 | d | d |
| 1 | 0 | f | f |
| 0 | 1 | d | g |
| 1 | 1 | f | g |

At frame end, a unit that is on writes its feed buffer (the delayed signal plus what the voices added) to ring frame
P; then P = (P + 1) modulo the ring length (ring length 0: P = 0).

### 3.4 FRAME END
MAIN L and MAIN R: sample = clamp16((sample x output volume) >> 12), volume unsigned 16-bit; stored as 80 words each
at the left / right output address. Then the echo rings are written (3.3).

## 4. Voices
### 4.1 The voice block - 0xC0 words; voice n is at (voice blocks address + n x 0x180 bytes)
| word | field | word | field |
|---|---|---|---|
| 00 | ON (0 = the voice is skipped) | 3C-3F | the last four input samples (4.4) |
| 01 | FINISHED (not 0 = the voice is skipped) | 54-57 | filter B memory: in1, in2, out1, out2 |
| 02 | pitch ratio R, 4.12 fixed point | 58-67 | AFC: sample store (4.3) |
| 04 | FRESH: the voice was just started | 68, 69 | filter A memory: last output, last input |
| 05 | AT END mark (4.3) | 80 | SOURCE (4.2) |
| 06 | HOLD: repeat one value instead of reading the sound | 81 | LOOPS (0 / not 0) |
| 08-1F | six SENDS of 4 words: buffer ID, volume goal, volume now, (meaning unknown) | 82, 83 | AFC history for the loop point: newest, older |
| 28 | PLACE: bits 8-14 = X, bits 0-6 = Y | 84 | bit 5: filter B on |
| 29 | placed: echo share (signed) | 85 | STOP ASKED |
| 2A, 2B | placed: volume now, volume goal (signed) | 88-89 | LOOP TO: sample number where a loop restarts |
| 2C | PLACED (not 0: 28-2B are used instead of the sends) | 8A-8B | END: sample number where the sound ends |
| 30 | fraction F of the play position | 8C-8D | BASE address of the sound |
| 32 | AFC: OWED | A4-A7 | filter B: k1, k2, m1, m2 (signed) |
| 33 | the HOLD value (signed) | A8 | filter A coefficient (unsigned; 0 = off) |
| 34-35 | POSITION (a sample number) | | |
| 36 | (source 33) RUN | | |
| 38-39 | NEXT address in sound memory | | |
| 3A-3B | LEFT | | |

Words 00-7F belong to the program: after a voice was processed they are all stored back. Words 80-BF are the
game's: never written. A skipped voice is not written at all.
The 0x80-word block (version table; voice n at n x 0x100 bytes) holds only parts of this table: its words 00-17 are
00-17, its 18-2F are 30-47, its 30-3F are 58-67, its 40-7F are 80-BF; every other field is 0 for it and is not
kept. Its words 00-3F are stored back.

Per voice, per frame: 80 input samples (4.2 - 4.4), the filters (4.5), mixing (4.6). Afterwards FRESH = 0, except
when HOLD is set.

### 4.2 Sources
HOLD not 0: the 80 input samples all equal the HOLD value, and nothing of 4.2 - 4.4 changes.

| SOURCE | kind |
|---|---|
| 0 | square wave, on half of the time |
| 3 | square wave, on a quarter of the time |
| 1 | saw wave |
| 7, 4, 11, 12 | pattern 0, 1, 2, 3 |
| 10 | pattern 0, wobbling |
| 5 | AFC, 5 bytes per group |
| 9 | AFC, 9 bytes per group |
| 8 | 8-bit samples |
| 16 | 16-bit samples |
| 33 | 16-bit samples in main memory |
| other | silence (reported once); everything else happens as usual |

WAVES. State: F (word 30) only. With p a 32-bit unsigned phase, per sample i = 0..79:
| source | phase at sample 0 | sample value | phase advance per sample | F afterwards |
|---|---|---|---|---|
| 0 | F x 2 | +0x4000 while bit 16 of p is 0, else -0x4000 | R | (p / 2) low 16 bits |
| 3 | F x 4 | +0x4000 while bits 16-17 of p are 0, else -0x4000 | R x 2 | (p / 4) low 16 bits |
| 1 | F | the low 16 bits of p, signed | R / 2 (whole) | p low 16 bits |
| 7, 4, 11, 12 | F x 64 | pattern[p / 65536] | R x 32, modulo 64 x 65536 | (p / 64) low 16 bits |
| 10 | as 7 | as 7 | as 7, and then p = ((p x 1024 + REAR R[i] x R) cut to 32 bits) / 1024 | as 7 |

RECORDED SOUNDS (5, 9, 8, 16, 33): this frame needs N = ((F + 80 x R) >> 12) new input samples (as 16 bits). They are
fetched (4.3) and resampled (4.4).

### 4.3 Fetching N input samples
A sound is a run of samples numbered from 0 at BASE. It ENDS in front of sample number END. A looping sound continues
with sample number LOOP TO - within the same fetch, as often as needed. A one-shot sound that is asked for a sample
past its end gives zeros from there on and is FINISHED (word 01 = 1) from then on.

8-BIT / 16-BIT (B = 1 or 2 bytes per sample, high byte first; an 8-bit sample is the signed byte x 256):
- What the block means between frames: NEXT = the address of the next sample; LEFT = how many samples there are
  before END.
- FRESH: the sound starts at sample number POSITION (so LEFT = END - POSITION, NEXT = BASE + POSITION x B).
- A loop: POSITION = LOOP TO (POSITION changes at no other time), LEFT = END - LOOP TO, NEXT = BASE + LOOP TO x B.
- AT END mark after a fetch: 1 if N was not 0, LEFT is now 0 and the voice did not become FINISHED (the sound stands
  exactly at its end; the loop, or FINISHED, comes when the next sample is asked for); otherwise 0.

AFC (G = 9 or 5 bytes per group - the SOURCE number; a group gives 16 samples; groups are decoded whole):
- A group: its first byte: high nibble = scale s, low nibble = pair number c (the 16 pairs of SET UP). Then 16
  codes: G = 9: 4 bits each, high nibble first, read as signed 4-bit, x 2048; G = 5: 2 bits each, from the top of
  each byte, read as signed 2-bit, x 8192. sample = clamp16((S x code + pair[c][0] x h1 + pair[c][1] x h2) >> 11)
  in 32 bits, S = 2^s as a signed 16-bit number, h1 / h2 = the sample before / the one before that. A run of groups
  that does not lie inside sound memory gives zeros and does not change the history.
- What the block means between frames: NEXT = the address of the next group to decode; LEFT = how many samples of
  the sound before END are not yet decoded (0 once the group that holds the end was decoded); OWED = how many
  decoded samples were not handed out yet (they are handed out first); words 66, 67 = the two newest decoded samples
  (67 the newest): the history for the next group.
- Only as many groups are decoded as the fetch needs, and never past the group that holds the end.
- The sample store (words 58-67) is rewritten on two occasions only (apart from words 66, 67 = the history, after
  every decode): at a loop (below); and at the end of a fetch that leaves samples OWED: then it is the last group
  decoded, and if the sound's end lies inside that group (LEFT = 0), the OWED samples are moved to the END of the
  store (the words in front of them keep the group's values). The OWED samples are always the last OWED words.
- FRESH: history 0, OWED = 0, LEFT = END, NEXT = BASE.
- A loop: NEXT = BASE + (LOOP TO / 16, whole) x G; history = words 82 (h1), 83 (h2); that one group is decoded into
  the store; OWED = 16 - (LOOP TO mod 16); LEFT = END - LOOP TO - OWED.
- A one-shot that becomes FINISHED keeps the LEFT it had when that fetch began (after FRESH), although its last
  groups were decoded.
- More than 64 loops within one fetch: zeros for the rest.

16-BIT IN MAIN MEMORY (source 33). P = word 34 alone (a 16-bit sample number); the samples are words at BASE + P x 2;
E = word 8A alone (where the sound wraps); E - P is taken as 16 bits; LEFT counts what the sound still has.
| case | samples | afterwards |
|---|---|---|
| N > LEFT | the LEFT samples there are, then the last of them repeated (0 if there was none) | P += LEFT; LEFT = 0; FINISHED = 1 |
| N <= LEFT, N <= E - P | N samples | LEFT -= N; RUN (word 36) = E - P (before P moves); P += N |
| N <= LEFT, N > E - P | the E - P samples up to the wrap, then the rest from the start of the WRAP ADDRESS = the 32-bit value in 88-89 | LEFT -= N; RUN = E - P (before); P = N - RUN (words 8C-8D are the game's and are not written) |

### 4.4 Resampling to 80 samples
Let L[0..3] = words 3C-3F and L[4..] = the N fetched samples; p0 = F (12 fraction bits).
| ratio | output sample i (0..79) |
|---|---|
| R >= 0x4000 (4.0 or more) | L[(p0 + (i + 1) x R) >> 12] |
| less | with p = p0 + i x R: row = bits 6-11 of p (0..63) of the resampling table; clamp16((2 x sum over k = 0..3 of row[k] x L[(p >> 12) + k]) >> 16) |
Afterwards, with pe = p0 + 80 x R: words 3C-3F = L[(pe >> 12) .. + 3]; the HOLD value (word 33) = the last output
sample; F = the low 12 bits of pe.

### 4.5 Filters (A first, then B)
- Filter A, when its coefficient c is not 0: out = clamp16((((in - last input) x c) >> 7) + last output). FRESH: both
  memories count as 0. The memories are stored (word 68 output, 69 input).
- Filter B, when bit 5 of word 84 is set and (k1, k2, m1, m2) is not (0x7FFF, 0, 0, 0):
  out = clamp16((k1 x in1 + k2 x in2 + m1 x out1 + m2 x out2) >> 15), in1 / in2 = the input one / two samples ago
  (the current input is not part of the sum), out1 / out2 = the output one / two samples ago; memory in words 54-57.

### 4.6 Mixing
A RAMP from volume v (signed 16-bit) by a change d (signed 16-bit) over the frame is a straight line with one step
per sample: with s = (d x 65536) / 80 (whole, towards 0), the volume at sample i is
w(i) = floor((v x 65536 + i x s) / 65536), and buffer[i] = wrap16(buffer[i] + ((w(i) x input[i]) >> 16)).
The volume "after the frame" is w(80).

SENDS (PLACED = 0; six or four, version table). For each send whose ID names a buffer: a ramp from "volume now" by
d = (volume goal - volume now) as 16 bits - or, in the version whose 2nd word is "the change itself", d = that word
(STOP ASKED writes its halved value into that same word);
afterwards volume now = the volume after the frame. (A send with ID 0 or an unknown ID is not mixed and keeps its
volume now.)
STOP ASKED: before that, every send's volume goal becomes its volume now / 2 (towards 0); if they are then all 0 the
voice is FINISHED (it still plays this frame).

PLACED (not 0): one sound in the square of the four speakers.
- T = the placing table. right = T[X], left = T[X xor 0x7F], rear = T[Y], front = T[Y xor 0x7F]; h = the version
  table's placing shift.
- STOP ASKED: first volume goal = volume now / 2 (towards 0); goal 0: FINISHED (it still plays this frame).
- Per corner (MAIN L = left x front, REAR L = left x rear, MAIN R = right x front, REAR R = right x rear), each
  result cut with wrap16: gain = product >> h; start = (gain x volume now) >> h; change = (gain x wrap16(goal -
  now)) >> h.
- Eight ramps: the four corners with (start, change); and the four echo feeds (main L, rear L, main R, rear R) with
  ((start x echo share) >> h, (change x echo share) >> h), each wrap16.
- Afterwards volume now = volume goal.

## 5. Sentinel's own additions (ours; added by the lead after the core, at these points)
- per voice, before mixing: the 80 samples, the voice number, its block (for the voice class and VOICE_PROBE);
- per ramp into MAIN L / MAIN R: (buffer, start, change) - the sliders' share is mixed beside it;
- PLACED voices: X, Y, volumes - NEW: they become placed sounds / Atmos objects, which is also how their REAR part
  reaches the listener (the old engine handed none over, and REAR L / R never reach the output there);
- frame start (clear the shares) and frame end (MAIN buffers + shares + output volume -> the host mixer).

## 6. What the engine offers the rest of Sentinel (new names: prefix sj_)
`int sj_select(u32 crc)` (1 = ours; does 2.1), `int sj_test_select(int row)` (tests: a version by its row), `void sj_mail(u32 mail)`, `void sj_state_save(StBuf *)`,
`void sj_state_load(StRead *)` (everything the engine remembers), counters `g_sj_frames`, `g_sj_cmds`,
`g_sj_voices` (voices processed). Environment JSYS_TRACE set: one line per mail and command on stderr.

## 7. Not known about the real console, and what Sentinel does (our rules; none is reached by a tested game)
| point | Sentinel's rule |
|---|---|
| the SHORT versions' DONE value | as in 2.4 (games accept it; not verified on a console) |
| commands 0A, 0B, 0E, and 04-09 | as in 2.4 |
| command 0C with 1 parameter (Pikmin 1, Animal Crossing) is the Game Boy Advance link handshake | not provided: DONE only (no link cable in Sentinel) |
| how many voices / flag words there can be | the engine must take V up to 4096 and flag word numbers up to 255 |
| how many commands can wait | the engine must hold at least 64 waiting words; a group that does not start with a command word is dropped |
| a release sent while nothing is rendered; unknown commands | the program stops for good |
| F = 0 | DONE in SHORT versions; nothing else happens, nothing is rendered |
| SPARE 1-3 (the console menu and Pikmin 1 send sound there) | kept as buffers, heard nowhere |
| REAR L / R and a final surround mix | not mixed into the output (section 5 gives them to the host mixer instead) |
| extra filtering at frame end in the Twilight Princess version | none |
| a third voice filter (words 40-53, 90-A3, bits 0-4 of word 84) | none |
| the fourth word of a send | ignored |
| the pattern step in the NTSC console menu | R x 32 as everywhere |
| the 0x80-word block's missing fields | 0, not kept |
| the ramp's exact stepping (the console steps more coarsely) | one step per sample (4.6) |
| the echo's half-buffer cross mix (3.2) | as stated there (not verified on a console) |
| ring length 0; sound memory out of range; endless loops | P = 0; silence; the 64-loop rule |
