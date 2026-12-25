# The GameCube "AX" sound program: what it does (behaviour description, no code)

Purpose of this page: Sentinel's own sound engine is written FROM THIS PAGE. Whoever writes it must not open
`runtime/ax.c`, `runtime/zelda.c` or any Dolphin source (they are another project's work under another licence). This
page states behaviour only: memory layouts the game itself defines (the SDK's voice block), the commands the game
sends, and the arithmetic the console's sound chip performs. Everything here can be checked from outside: the test
`tools/audit/axtest.py` (an independent model) and a black-box comparison against the old engine's output.

All guest values are big-endian. "Word" = 16 bits. An address in a command or a voice block is a 32-bit value stored
as two words, high word first; RAM addresses may arrive with or without the 0x80000000 base: always use the low 25
bits (RAM starts at guest 0x80000000).

## 1. How the game talks to the sound program
- The game uploads a small sound program to the DSP and then, every 5 ms, sends a COMMAND LIST: first a mail whose
  high half is 0xBABE and whose low half is the list's length, then the list's RAM address. `runtime/hw.c` (ours)
  already handles the mails; the engine is handed (list address, length in words) and runs the whole list at once.
- Which sound program is running is recognised by the standard CRC-32 of its bytes (hw.c hands the engine the
  program's RAM address and byte length). The AX programs of the games this was checked on: 0x6a696ce7 (the OLDEST
  version, "old layout" below: Super Monkey Ball, Melee, Metroid Prime, Hot Pursuit 2, ...), 0x4cb8233b (NightFire,
  F-Zero GX, Soul Calibur II, ...), 0xd9d066ea (From Russia with Love, Star Fox Assault, ...), 0xeb79c705 (Everything or
  Nothing, Prince of Persia), 0x8a7a05e2 (Mario Power Tennis). A new game's program joins the list when the game has
  been checked. Environment NOAUDIO set = claim nothing.
- One frame = 5 ms = 160 samples at 32 kHz, processed as 5 blocks of 32 samples (1 ms each).

## 2. The nine mixing buses
Nine buses of 160 signed 32-bit samples: MAIN left / right / surround, AUX A left / right / surround, AUX B left /
right / surround. Voices add into them; commands move them to and from RAM (as 160 32-bit words per bus) so the game's
own effect code (reverb, chorus - it runs on the CPU) can process the aux buses and hand them back.

## 3. The command list
A list is short (games send well under 200 words). Sentinel's own safety bound: a list longer than 1024 words is
reported and ignored. Commands are one word followed by their arguments:

| cmd | arguments | what happens |
|---|---|---|
| 00 | address | START OF FRAME. At the address: nine entries of 6 bytes (32-bit signed start value, 16-bit signed step), in the order main L, main R, main S, aux A L, R, S, aux B L, R, S. Each bus: if the start value is 0 the bus is all zero, otherwise sample j = start + j x step. |
| 01 | address, 3 volume words (main, aux A, aux B) | At the address: three blocks of 160 32-bit samples. For EACH of the three bus groups (main, aux A, aux B) the same three blocks are added to that group's left / right / surround, scaled by that group's volume: (sample x volume) >> 15, 64-bit, volume unsigned. |
| 02 | address | remember the address of the first voice block |
| 03 | - | PROCESS every voice in the list (section 4) |
| 04 / 05 | write address, read address | aux A (04) / aux B (05) exchange: if the write address is not 0, store that aux group's L, R, S (3 x 160) there; then read 3 x 160 from the read address and add them to main L, R, S. |
| 06 | address | store main L, R, S (3 x 160) at the address |
| 07 | address | read 160 samples; main L = main R = them; main S = 0 |
| 08 | 10 words | ignored |
| 09 | read address | as 05 with no write |
| 0A, 0B, 0C | - | nothing |
| 0D | address, length word | continue with ANOTHER list: load it (same size rule) and go on from its first word |
| 0E | surround address, stereo address | OUTPUT: store main S (160 x 32-bit) at the surround address; at the stereo address store 160 pairs of 16-bit samples, RIGHT first then LEFT, each bus sample clamped to -32768..32767 |
| 0F | - | end of the list |
| 10 | upload address, download address | store aux B L and R (2 x 160) at the upload address; read 2 x 160 from the download address: they REPLACE aux B L / R and are also added to main L / R |
| 11 | address | read 160 samples; main L = minus them, main R = them, main S = 0 |
| 12 | threshold word, release word, table address | COMPRESSOR (below) |
| 13 | six addresses | store aux A L, R, S (3 x 160) at the 1st; store aux B S (160) at the 2nd; read 160 from each of the 3rd..6th and add them to main L, main R, aux B L, aux B R |
| other | | report once, stop the list |

A list also ends when its last word was used. In 0E the surround block is stored first; in 04 / 05 the stores come
before the reads. Sentinel's own safety bound guards against lists that chain through 0D for ever (any generous
number of commands per frame).

COMPRESSOR (12). Facts:
- The table at the given address is rows of 160 unsigned gain words (row r is r x 320 bytes in).
- "Loud frame" = some sample of main L or main R has a magnitude above the threshold word (unsigned).
- The engine keeps one number P (0 at start; part of the save state).
- Applying a row: main L and main R sample i become (sample x gain[i]) >> 15 (64-bit product, kept as 32 bits).

| frame | P before | row applied | P after |
|---|---|---|---|
| loud | any | P | the release word |
| not loud | above 0 | 11 + (P - 1) | P - 1 |
| not loud | 0 | none | 0 |

## 4. Voices
### 4.1 The voice block (the SDK's AXPB) - offsets in words
The voices form a linked list; each block names the next (0 = end; stop after 512 voices in any case).

| word | field | word | field |
|---|---|---|---|
| 0-1 | next block address | 50 | envelope: current volume (SIGNED) |
| 2-3 | this block's address | 51 | envelope: volume step per sample (signed) |
| 4 | resampler type: 0 polyphase, 1 linear, 2 none | 52-54 | unused |
| 5 | filter choice for type 0 (0 / 1 / 2 = 8, 12, 16 kHz) | 55 | looping (0 / 1) |
| 6 | mixer control (4.6) | 56 | sample format (4.3) |
| 7 | running (plays only when exactly 1) | 57-58 | loop start address |
| 8 | "stream" flag (1 = fed continuously by the game) | 59-60 | end address |
| 9-26 | nine (volume, volume step) pairs in this order: main L, main R, aux A L, aux A R, aux B L, aux B R, aux B S, main S, aux A S | 61-62 | current address |
| 27-33 | delay effect (ignored) | 63-78 | 16 ADPCM coefficients (8 pairs, signed) |
| 34-38 | number of parameter updates in each of the 5 blocks | 79 | gain (PCM) |
| 39-40 | address of the update table | 80 | predictor / scale byte |
| 41-49 | "last value" per bus, order: main L, aux A L, aux B L, main R, aux A R, aux B R, main S, aux A S, aux B S | 81, 82 | history: previous sample, the one before |
| | | 83-84 | pitch ratio, 16.16 fixed point |
| | | 85 | fractional position (16 bits) |
| | | 86-89 | the last four input samples, oldest first |
| | | 90, 91, 92 | at the loop point: predictor / scale, previous sample, the one before |
| | | 93-96 | low-pass: on, last output, a0 (unsigned), b0 (signed) |
| | | 97 | loop counter |

OLD LAYOUT (program 0x6a696ce7): the four low-pass words do not exist; the loop counter is word 93. No low-pass.
After a voice was processed, every word 0..97 (0..93 old) is written back.

### 4.2 Per voice, per frame
The update table is a plain sequence of pairs of words (field offset in words, new value). Sentinel's rule (our own
choice; the SDK only says "the next N updates before each millisecond"):
- A cursor starts at pair 0 for every voice, every frame.
- Before each of the 5 blocks: N = that block's count word (34-38) as it is at that moment; the N pairs at the cursor
  are applied in order; the cursor moves on by N.
- At most 64 pairs are used per voice per frame (our bound); pairs past it are dropped.
- An offset is in the game's OWN layout numbering (old layout: 0..93); an offset outside the block is ignored.
The update table's address (words 39-40) is taken once, before the first block. The next voice's address is taken
from the block after all five blocks. In each block, after the updates, if running is
exactly 1, make 32 samples: read + resample (4.3, 4.4) -> envelope -> low-pass -> mix into the buses (4.5).

### 4.3 Reading samples from sound memory (ARAM, 16 MB)
Addresses: loop start and end use their low 30 bits; the current address ignores bit 30. Format word: bits 0-1 the
unit (0 = 4-bit nibbles, 1 = bytes, 2 = 16-bit words - addresses count in these units), bits 2-3 the decoding
(0 = ADPCM, 2 = PCM), bits 4-5 the PCM shift (0 -> 11, 1 -> 0, 2 -> 16). In practice: 0x00 ADPCM, 0x0A 16-bit PCM,
0x19 8-bit PCM. Values the SDK never sets (decoding 1 or 3, shift choice 3, unit 3): Sentinel's rule = any decoding
other than 0 is PCM, shift choice 3 is shift 0, unit 3 reads as silence (raw 0); PCM with unit 0 takes the nibble
as 0..15; ADPCM always addresses nibbles whatever the unit bits say.

ADPCM (the standard GameCube DSP-ADPCM): data comes in frames of 16 nibbles; the first two nibbles are a header byte
(low 7 bits kept): bits 4-6 choose one of the 8 coefficient pairs (c1, c2), bits 0-3 are the scale shift.
- sample = clamp16( (1 << scale) x nibble(signed 4-bit) + ((0x400 + c1 x prev + c2 x prev2) >> 11) ); the history
  shifts (prev2 = prev, prev = sample).
- Then the address moves on by one nibble, and one of these rows holds (Sentinel's rule; a well-formed sound never
  has its end address on a header nibble, and Sentinel gives such data no special treatment):

| the address after the step | the chip reads a header | the voice reached its END |
|---|---|---|
| a multiple of 16 (a new frame), and it is end + 1 | yes | yes |
| a multiple of 16, not end + 1 | yes | no |
| end + 1, not a multiple of 16 | no | yes |
| anything else | no | no |

  Reading a header: that frame's header byte becomes the predictor / scale and the address skips the two header
  nibbles. END (it comes after the header read): address = loop start, END EVENT. (So a one-shot sound that ends on
  the last nibble of a frame leaves the following frame's header byte in the predictor word.)

PCM: raw = the 16-bit word (signed), or the byte taken as 0..255; the gain word is signed. sample = ((gain x raw) >> shift) + ((c1 x prev)
>> shift) + ((c2 x prev2) >> shift), cut to 16 bits WITHOUT clamping (c1, c2 chosen by the predictor byte as for
ADPCM; games set gain 0x800 with shift 11 and zero coefficients, i.e. the plain sample). History shifts; the address
moves on by one unit; end test: address equals end + 1.

END EVENT: looping voice: predictor / scale = the loop point's (low 7 bits); if the stream flag is not 1 the history
becomes the loop point's two samples; if it is 1 the history is kept and the loop counter goes up by one. Voice not
looping: running = 0 and every further sample of this block is 0.

### 4.4 Pitch (resampling)
State: the 16.16 ratio, the 16-bit fractional position, the four last input samples h0 (oldest) .. h3 (newest).
- Types 0 and 1: for each of the 32 outputs: position += ratio; for every whole step in it (65536) read one new input
  sample into the history (dropping the oldest). With the remaining fraction f: output = (h0 x (65536 - f) + h1 x f)
  >> 16, i.e. a straight line between the two OLDEST of the four; f = 0: output = h0.
  (The real chip filters type 0 through four taps of a table in its ROM. Sentinel's "Clearer sound" option does its
  own 4-tap filter there - our own table, see 5; without the option type 0 is the straight line.)
- Type 2: the 32 outputs are 32 input samples as they are; the history becomes the last four.
Afterwards the fractional position, current address, the two history samples and the predictor / scale are stored.

### 4.5 Envelope, low-pass, mixing
- Envelope: sample = clamp16((sample x volume) >> 15), volume signed; then volume += step (16-bit wrap).
- Low-pass (not in the old layout; when the "on" word is not 0): out = clamp16((a0 x in + b0 x last out) >> 15), computed without
  overflow (64-bit); last out is stored.
- Mixing: for each bus the mixer control enables: contribution = clamp16((sample x volume) >> 15), volume unsigned
  16-bit; added to the bus; if that bus RAMPS the volume grows by its step after every sample (16-bit wrap) and is
  stored back; the bus's "last value" word = the last contribution.

### 4.6 Mixer control
NEW versions - bits: 0x0001 main L, 0x0002 main R, 0x0004 main S, 0x0008 the three main buses ramp; 0x0010 aux A L,
0x0020 aux A R, 0x0040 aux A L / R ramp, 0x0080 aux A S, 0x0100 aux A S ramps; 0x0200 aux B L, 0x0400 aux B R,
0x0800 aux B L / R ramp, 0x1000 aux B S, 0x2000 aux B S ramps.
OLD layout: main L and main R are always fed. Bit 0x08: every fed bus ramps. Bit 0x10 = the game mixes Dolby Pro
Logic II itself. The other buses, by the low three bits (rows) - "x" = fed:

| bit 0x10 | bits 0-2 | aux A L,R | aux A S | aux B L,R | aux B S | main S |
|---|---|---|---|---|---|---|
| clear | 0 | | | | | |
| clear | 1 | x | | | | |
| clear | 2 | | | x | | |
| clear | 3 | x | | x | | |
| clear | 4 | | | | | x |
| clear | 5 | x | x | | | x |
| clear | 6 | | | x | x | x |
| clear | 7 | x | x | x | x | x |
| set | 0 | | | x | | |
| set | 1 | x | x | x | | |
| set | 2-7 | | | | | |

## 5. Sentinel's own additions (ours; they live in the engine too)
These parts of the old file are Sentinel's own work and are moved over AS THEY ARE by the lead (not rewritten): the
"Clearer sound" filter tables, the Music / Voices / Effects classes (stereo pairs, streams, the MusyX voice flag), the
slider deltas and height shares (soundmix.c), placing sounds (direction from the main L / R / S volumes, constant-power
gains), the moving sound objects (sobj.h), the room echo move, VOICE_PROBE. The new engine's first step is the CORE
(sections 1-4) with clearly marked hook points:
- per voice per block, after the envelope and low-pass and before mixing: (voice address, the 32 samples, the bus
  bits, the main L / R / S volumes before and after);
- per bus contribution of main L / R / S (the value added);
- at 00 (frame start), at 0E (output: the clamped L / R), at 12 (the gain row), at the aux returns (04 / 05 / 09 /
  10 / 13: which block came back and from where), at 06 / 07 / 11 (address).
With every hook unused the engine must produce exactly the bytes described above.

## 6. What the engine offers the rest of Sentinel (new names: prefix sx_)
- run a command list (address, length in words); recognise a program (address, byte length) -> 1 when it is AX;
- save state: the program's CRC, the old-layout flag, the compressor counter;
- a test entry that selects the layout without a program;
- counters: voice-blocks processed, the output peak.
