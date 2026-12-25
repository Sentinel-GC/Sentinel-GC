#!/usr/bin/env python3
"""Part of Sentinel GC (see README.md). usage: options: --check env: -"""









import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))



_MIXPCT = [('', '100 % (default)'), ('0', 'off')] + [(str(p), f'{p} %') for p in range(10, 160, 10) if p != 100]

_UPPCT = [('', '0 % - ear level (default)')] + [(str(p), f'{p} %' + (' - all overhead' if p == 100 else '')) for p in range(10, 110, 10)]
_FILLPCT = [('', 'off (default)')] + [(str(p), f'{p} %') for p in range(10, 110, 10)]
_FADE = [(str(v), f'Front {-v}') for v in range(-10, 0)] + [('', 'centre (default)')] + [(str(v), f'Rear {v}') for v in range(1, 11)]
_ECHODB = [(str(v), f'{v:+d} dB') for v in range(-6, 0)] + [('', '0 dB (default)')] + [(str(v), f'{v:+d} dB') for v in range(1, 7)]
_BAL = [(str(v), f'Left {-v}') for v in range(-10, 0)] + [('', 'centre (default)')] + [(str(v), f'Right {v}') for v in range(1, 11)]
def _mins(default, top):
    vals = [x / 2 for x in range(2, 2 * top + 1)]
    fmt = lambda v: (f'{v:g} min' if v != int(v) else f'{int(v)} min')
    return [('', f'{fmt(default)} (default)'), ('0', 'off')] + [(f'{v:g}', fmt(v)) for v in vals if v != default]


SETTINGS = [
    ('PLAY_RECOMMENDED', 'Play with recommended settings',
     'On (the default): the game starts with the settings the developer recommends for it (shown on the game card with the '
     'reason, from proof such as your own runs). Choosing a different value yourself switches this off for that game, so '
     'your choice is what runs. Off: '
     'exactly your own settings and the all-games ones. Your own choices are kept either way.',
     [('', 'On (default)'), ('0', 'Off')]),
    ('WIDESCREEN', 'Widescreen (16:9)',
     'Shows more of the 3D world at the sides and fills a 16:9 screen (like Dolphin\'s widescreen hack). Chosen before '
     'the game starts - restart the game after changing it. Menus and the 2D parts look stretched; things at the far '
     'edges can appear late (the game only draws what fits its own 4:3 view).', [('', 'off (default)'), ('1', 'on')]),
    ('HDTEX', 'HD textures',
     'Which HD textures the game uses (the HD textures section of the game card). Pack = a Dolphin pack you imported; '
     'AI = what "Make HD textures (AI)" made. Pack + AI fill: the pack wherever it has a texture, the AI for the rest. '
     'Your choices: only the versions you chose in the texture gallery ("Use this one", your own imports), every other '
     'texture original (your choices also win in the other modes). '
     'Every texture without an HD version stays original. Takes effect when the game starts; in the game the in-game menu '
     'and Shift+T switch between them.',
     [('', 'off (default)'), ('1', 'on - the best there is'), ('pack', 'Pack only'), ('fill', 'Pack + AI fill'), ('ai', 'AI only'),
      ('mine', 'Your choices')]),
    ('HDCOLLECT', 'Collect new textures for the AI',
     'While you play, every texture the game shows for the first time is saved once (in the background) so "Update AI '
     'textures" can upscale it - for games whose textures Sentinel cannot read from the disc, or places you had not '
     'visited. Movies and animations are skipped. Off by default.', [('', 'off (default)'), ('1', 'on')]),
    ('HDTEX_MB', 'HD texture memory',
     'How much graphics-card memory HD textures may use; the least recently used are dropped beyond it (they come back '
     'when needed). Lower it if the game stutters with HD textures on a 2 GB card.',
     [('', '1024 MB (default)'), ('512', '512 MB'), ('768', '768 MB'), ('1536', '1536 MB'), ('2048', '2048 MB'), ('3072', '3072 MB')]),

    ('TEXMIPS', "Game's own mipmaps",
     'Distant textures use the smaller copies the game itself stored with them (mipmaps), as on the console: floors, '
     'walls and grass far away stop shimmering and crawling. Before v1.84 only the full-size copy was used. Off by '
     'default while it is new - turn it on and compare. Graphics card renderers (OpenGL / Vulkan).', [('', 'off (default)'), ('1', 'on')]),
    ('ANISO', 'Sharper textures at an angle',
     'Anisotropic filtering: textures seen at a steep angle (a road or floor stretching away) stay sharp instead of '
     'blurring. Works on textures that have mipmaps - HD texture packs, and the game\'s own with "Game\'s own mipmaps" '
     'on. A little more graphics card work at 16x. Some games look wrong with it and keep it off (Swiss\'s list).',
     [('', 'off (default)'), ('0', 'off'), ('2', '2x'), ('4', '4x'), ('8', '8x'), ('16', '16x')]),
    ('CPU_TUNE', 'Build games for this PC\'s processor',
     "Games are built on your own PC, so they can use everything its processor has (v2.00g): newer instructions and the single-step multiply-add. Measured on NFSU: the game's code about 4-5 % faster on top of the engine's own speed work; every result stays exactly the same. A game picks it up at its next Update (Library: Update, or Update every game). Off by default until your Speed test agrees.",
     [('', 'off (default)'), ('native', 'on')]),
    ('GX_THREAD', 'Graphics on a 2nd core (keep on)',
     'Graphics work runs beside the game on another CPU core (faster). Turn it off if the game hangs, stutters or '
     'flickers - and tell the developer.', [('', 'on (default)'), ('0', 'off')]),
    ('IDLE_SLEEP', 'CPU heat saver',
     'While the game is waiting for its next frame, the CPU sleeps instead of spinning (v1.78): the game thread uses '
     'far less of a core (Hot Pursuit 2 race: 99 % -> 39 %), so the PC runs cooler and quieter. Same frame rate in '
     'The developer\'s tests; turn it off if a game feels less smooth with it - and tell the developer. "on + game waits" (v1.83) also '
     'stops the spinning inside the game\'s own wait loops (Hunter waits like that for 8-12 % of every frame). Takes effect '
     'when the game starts. v2.02c: the developer proved it game by game (same speed, recordings replay exactly) - those games '
     'have it recommended (on with "Play with recommended settings"); "on + game waits" only where it was proven.',
     [('', 'off (default)'), ('1', 'on'), ('2', 'on + game waits')]),
    ('DVD_SPEED_MBPS', 'Disc speed',
     'How fast the game\'s disc is read (v1.75e). "fast" = about 5x a real GameCube: short loading screens. "real '
     'console" = the speed the games were made for (~3 MB/s): loading takes as long as on the console. The frame rate is '
     'the same either way. A few games need "real console" - Soul Calibur II\'s Weapon Master map froze on a load with '
     'fast (it expects its pieces in the order it asked for them); those games have it recommended. If a game freezes '
     'on a loading screen, try "real console" and tell the developer.',
     [('', 'fast (default)'), ('3', 'real console')]),
    ('STATE_CARD', 'Memory card goes back with a save state',
     'v2.02c3: every save state keeps a copy of the memory card as it was at that moment, and '
     'loading the state puts that card back - the game\'s memory and its card then agree, so a later in-game save can '
     'never be damaged by an older state. The card it replaces is copied to Save backups first (named with the date and '
     'time), so a newer in-game save is never lost. Off: the old way - the card stays as it is.',
     [('', 'on (default)'), ('0', 'off - the card stays as it is')]),
    ('AUTOSAVE', 'Autosave',
     'Saves the game for you while you play (v1.75e) into two slots of their own, Auto 1 (every few minutes) and Auto 2 '
     '(less often), so there is always a recent place and an older one to go back to. Your slots 1-10 are never touched. '
     'Load them like any save state (the in-game menu\'s Load state, the game card) or press Shift+F7 for the newest. '
     'It saves in the background (a small "Saving..." shows in the corner) and waits while the game loads from the disc.',
     [('', 'off (default)'), ('1', 'on')]),
    ('AUTOSAVE1_MIN', 'Auto 1 every', 'Minutes of play between saves into Auto 1 (when Autosave is on). If it would come within a '
     'minute of Auto 2, it waits until a minute after it - they never save together.', _mins(3.5, 15)),
    ('AUTOSAVE2_MIN', 'Auto 2 every', 'Minutes of play between saves into Auto 2 (when Autosave is on) - the older fallback.', _mins(10, 30)),
    ('REWIND', 'Rewind',
     'Keeps a rewind point every minute of play, the last 5 (v2.01q). In the game, hold L, R and Z and press Start: the '
     'Rewind row goes back 1 to 5 minutes (left / right picks how far), and Undo brings you back. Further back: your '
     'save states, the Quick save or Autosave. Each point is saved in the background; if you ever feel a tiny pause '
     'once a minute in a game, turn it off for that game.',
     [('', 'on (default)'), ('0', 'off')]),
    ('VTXTHREADS', 'Vertex helper threads',
     'Extra CPU threads that prepare 3D models for the graphics card (big help in Hot Pursuit 2 races). "off" = the '
     'way before v1.44f.', [('', 'automatic (default)'), ('0', 'off'), ('1', '1'), ('2', '2'), ('3', '3'), ('4', '4')]),
    ('VTXCHUNK', 'Vertex helpers: share every draw',
     'Lets the vertex helper threads share even a single 3D model: each one is split into small pieces of 32 points that '
     'all helpers work on at once. Games that change the drawing state almost every model (Metroid Prime: the helpers did '
     'about 11 % of the work before) give the graphics thread more time. Same picture either way. "off" = the way before '
     'v2.00t; the Speed test row "Shared vertex work" measures it on your PC.', [('', 'off (default)'), ('32', 'on')]),
    ('PEEK_LATE', 'Fast screen reads',
     'Some games look at their own picture while drawing it - Sonic Riders reads the depth behind its light flares about '
     'six times a frame. Normally the game stops at every such read until the graphics card has finished everything sent '
     'so far (Sonic Riders races at 4x: about 12 ms of waiting in every frame). Fast: the game gets the answer of the '
     'last read near that point at once, and the fresh answer serves the next frames - a flare appears or fades a frame '
     'or two later than on a GameCube. Automatic (the default, v1.99t): Sentinel measures, while the game plays, how '
     'close those earlier answers come to the exact ones, and answers fast only while they are close (it goes back to '
     'exact answers by itself when they are not); a game that reads rarely always gets exact answers. On: always fast. '
     'Off: always exact (as before v1.99p). Recordings replay exactly either way.',
     [('', 'automatic (default)'), ('1', 'on'), ('0', 'off')]),
    ('VK_COPY_NOWAIT', 'Vulkan: copies without waiting',
     'Vulkan only. Some games copy part of their picture into memory and read it (Metroid Prime: 1,826 such copies in '
     'one test session). On Vulkan each such copy made the game wait until the graphics card had '
     'finished the frame before - OpenGL never did. On (v1.99s): the copy is sent to the card at once and the game '
     'carries on until it really needs the bytes, like on OpenGL; the picture and the game are exactly the same either '
     'way. Off (the default for now): the old way. New - turn it on and compare; it becomes the default once your PC '
     'shows it is fine.', [('', 'off (default)'), ('1', 'on')]),
    ('VK_PRESENT_EARLY', 'Vulkan: send the drawing before waiting for the screen',
     'On Vulkan, Sentinel handed each finished frame to the graphics card tied to "wait until the screen has a free '
     'picture" - so the card could not start that frame until the next screen refresh, and the drawing thread waited for '
     'it (a Rogue Leader Speed test: 4.5 ms of every frame spent there, OpenGL 0.2 ms; Vulkan 49 fps, '
     'OpenGL 59.5). On (v2.00p): the drawing goes to the card at once and only the last copy onto the screen waits. The '
     'picture is the same. Off: the old way. v2.01q: RECOMMENDED FOR EVERY GAME (the game card\'s "Play with recommended '
     'settings") after a Speed test of 51 games: the slowest 1 %% of frames 17 ms instead of 43, 4 %% more '
     'frames a second, Crash Nitro Kart 89 -> 239 - except Cel Damage and Crazy Taxi, a little slower with it.'.replace('%%', '%'), [('', 'off (default)'), ('1', 'on')]),
    ('VTXCACHE', 'Keep 3D shapes on the graphics card',
     'Every frame Sentinel turned each shape the game draws into the graphics card\'s form again and sent it over - in '
     'a Hot Pursuit 2 test race 283,000 points, 39 MB a frame, although 99.4 %% of them were exactly the '
     'frame before\'s. On (v2.02c3): each shape is converted once, kept on the graphics card and drawn from there while '
     'the game has not changed it; only new shapes are converted. The picture is the same (every reference frame checked '
     'pixel for pixel). Vulkan and OpenGL (OpenGL needs a driver with buffer storage - yours has it). Off (the default '
     'until your Speed test shows it helps on your PC): the old way.'.replace('%%', '%'),
     [('', 'off (default)'), ('1', 'on')]),
    ('TEXHASH_FAST', 'Faster texture change check',
     'Every frame Sentinel re-reads each texture the game draws with, to see whether the game changed it. In a Rogue '
     'Leader test session that check was the busiest part of Sentinel\'s own drawing code - 1.5 ms of every frame - '
     'although almost no texture changed. On (v2.00q): the same check reads the data in four streams side by side, so '
     'it takes a fraction of the time; a changed texture is still found. Textures the game keeps in the console\'s '
     'texture memory (Rogue Leader binds ~57 a frame) are only re-read when that part of the memory was written. '
     'Both renderers. Off (the default for now): the '
     'old way. New - the Speed test row "OpenGL + faster texture check" measures it on your PC.', [('', 'off (default)'), ('1', 'on')]),
    ('VK_SUBMIT_THREAD', 'Vulkan: send frames from a 2nd thread',
     'Vulkan only. Handing each finished frame to the graphics card driver (and showing it) took the graphics thread '
     '5-9 ms of every Metroid Prime frame in test sessions - time the game then waited. On (v2.00i): a thread of its own '
     'does that hand-over while the graphics thread already prepares the next frame. The picture is exactly the same '
     'either way. Off (the default for now): the old way. New - turn it on and compare (the Speed test shows the '
     'difference); it becomes the default once your PC shows it is fine.', [('', 'off (default)'), ('1', 'on')]),
    ('XFB_TEX', 'Screen read back as a texture',
     'A few games draw the picture that was just on screen back as a texture - Star Wars: Rogue Leader does it for the '
     'half-second fade after you choose a save and between its menus. Sentinel used to hand the game whatever old '
     'bytes lay in that memory: coloured static. Clean (v2.00n, recommended for Rogue Leader): the game gets the '
     'picture that was shown - the screen simply fades out. Console: the picture\'s bytes are put into the game\'s '
     'memory the way a GameCube stores them and read in the format the game asks for, as the hardware does - Rogue '
     'Leader then shows static after the save select (it loads data into that very buffer first) and the old screen '
     'in green and pink stripes between menus; most likely what a real console shows. Off (the default for every '
     'other game): the old way. Costs nothing while playing: the picture stays on the graphics card and is only '
     'fetched during such a fade.', [('', 'off (default)'), ('clean', 'clean fade'), ('console', 'as the console\'s bytes')]),
    ('CP_STATUS_NOWAIT', 'Sound keeps going while the game waits for graphics',
     'Some games ask the graphics chip "are you finished?" over and over (Rogue Leader about 40,000 times a second, Hot '
     'Pursuit 2 every frame). Sentinel used to hold the whole game still at that question until its drawing thread had '
     'caught up, and the game cannot make sound while it is held: Hot Pursuit 2 and Rogue Leader lost 20-25 %% of their '
     'sound that way. On (the default since v2.02c3): the game is told "not yet", like on a real GameCube, and carries '
     'on - sound included - until the picture is ready. (Before v2.02c3 this setting forgot to tell the game when the '
     'graphics chip had reached its breakpoint - that was why Rogue Leader sounded worse with it in November.) Off: '
     'the old wait. Recordings replay exactly either way.',
     [('', 'on (default)'), ('0', 'off - the old wait')]),
    ('CLOCK_CATCHUP', 'Steady sound after the game waits',
     'When the PC makes the game wait a moment (most often for its graphics thread), Sentinel pauses the game\'s clock '
     'and afterwards runs it a little faster until the lost time is made up - 25 %% faster by default. Music that '
     'streams with the game\'s clock then plays slower and faster in turn: the "record player" sound in a Two Towers '
     'recording (12 s of such waits). Gentle (v2.01c): the clock makes the time up at 3 %% - about half a '
     'semitone, hardly heard - so the game runs a little behind for a moment instead (at most 0.2 s). Off: the default '
     '25 %%. New - try it in Two Towers and Rogue Leader; it becomes the default once your PC shows it sounds better.'.replace('%%', '%'),
     [('', 'default (25 %)'), ('3', 'gentle (3 %)')]),
    ('AUDIO_CATCHUP', 'Sound keeps its pace after a late moment',
     'The GameCube plays its sound in small pieces, one every 5 ms, and never falls behind. In Sentinel a piece can start '
     'late when the PC is busy for a moment; Sentinel then spaces the next pieces out a little so the game has time to mix '
     'them - and until now it also moved its whole sound clock later each time, so that time was never made up. A Rogue '
     'Leader test session lost 10 to 14 %% of its sound that way: the sound ran dry about once a second (770 '
     'short gaps in 12 minutes, 64 seconds of silence) - the grainy, choppy sound. On (v2.00o; v2.01q: recommended for '
     'every game): the '
     'clock keeps its pace and the late pieces are made up right after. Off: the old way. The picture and the game do not '
     'change, only when the sound pieces start. Recordings replay exactly either way.'.replace('%%', '%'),
     [('', 'off (default)'), ('1', 'on')]),
    ('AUDIO_WAITMIX', 'Sound waits for the game\'s mix',
     'The GameCube plays its sound in small pieces; the game mixes the next piece a moment after it is told the last one '
     'started. In Sentinel a piece could start before that mix was done and then played whatever older sound was still in '
     'its memory - in a Rogue Leader test session 16 %% of the pieces, a grainy sound. On (v2.00r): a piece '
     'waits for the game\'s mix, at most 5 ms (the sound clock makes it up). Off: the old way. Only sound timing changes; '
     'recordings made with it on replay with it on.'.replace('%%', '%'),
     [('', 'off (default)'), ('1', 'on')]),
    ('AUDIO_SMOOTH', 'Smooth sound speed',
     'When the game makes its sound a little late, Sentinel plays it a touch slower so your speakers never run dry. Until '
     'now it picked a new speed every few milliseconds and re-blended every sample to do it - a Rogue Leader test session '
     'was slowed for 30 of 117 seconds: a warble and dull, grainy highs, "like a record player". On (v2.00r, '
     'on for Rogue Leader): while the sound buffer is in its normal range the sound passes through untouched; outside it '
     'the speed changes slowly (at most 1 %% a second) and a smoother blend keeps the high notes. Off: the old way. Only '
     'what your speakers get changes - the game, its timing and recordings do not.'.replace('%%', '%'),
     [('', 'off (default)'), ('1', 'on')]),
    ('GPU_SCALE', 'Resolution',
     'How many times the GameCube resolution the picture is drawn at. Higher = sharper, more work for the graphics card. '
     'With HD textures on, the default is 2x (HD detail needs the pixels). "automatic" (v1.83) learns what your graphics '
     'card can do, game by game: the first time a game starts at 3x; each time you quit, Sentinel looks at whether the '
     'graphics card kept up. If the game slowed down because of it for a good part of the session, the next start is one '
     'step lower; after two sessions with plenty of room to spare it goes one step higher again (never above 4x, never '
     'below 1x). It changes only when a game starts, never in the middle of play. If a lower step does not make the game '
     'smoother, the slowdowns are not the graphics card and it goes back up and stays there. What it chose and why is in '
     'the game\'s log ("[autoscale]") and in autoscale.json in the game\'s folder (delete that file to start over).',
     [('', 'engine default (2x with HD textures)'), ('1', '1x (original)'), ('2', '2x'), ('3', '3x'), ('4', '4x'),
      ('auto', 'automatic (learns what this PC can do)')]),
    ('PICTURE_FILTER', 'Picture filter',
     'A look for the finished picture (v1.52): "CRT TV" = scanlines, a soft screen mask, a slight curve; "scanlines" only '
     'the lines; "smooth edges" softens jagged edges; "sharpen" makes textures crisper. Only what you see changes - the '
     'game, recordings and screenshots for the developer stay unfiltered. The in-game menu switches it while you play.',
     [('', 'off (default)'), ('crt', 'CRT TV'), ('scanlines', 'scanlines'), ('smooth', 'smooth edges'), ('sharpen', 'sharpen')]),
    ('FILTER_STRENGTH', 'Filter strength', 'How strong the picture filter is.',
     [('', 'medium (default)'), ('low', 'low'), ('high', 'high')]),
    ('PIC_AUTO', 'Auto while playing',
     "Picture Auto keeps tuning while you play (v2.00g): about twice a second it looks at a tiny copy of the picture and moves brightness / contrast / gamma / shadows / highlights slowly toward what suits the scene - a flash is ignored, a new scene is followed in a second or two, a black or loading screen holds. Your own picture values stay on top. Costs almost nothing (no waiting for the graphics card). The in-game menu switches it while you play.",
     [('', 'off (default)'), ('live', 'on')]),
    ('PIC_AUTO_STRENGTH', 'Auto strength',
     "How much Auto may change the picture - for the Auto button and for Auto while playing (v2.00g): 100 % = all it suggests, 30 % = a gentle nudge, 0 % = nothing. Also a slider on the in-game menu's Picture tab.",
     [('', '100 % (default)')] + [(str(v), f'{v} %') for v in range(0, 100, 10)]),
    ('PIC_BRIGHTNESS', 'Brightness',
     "Lighter or darker overall. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_CONTRAST', 'Contrast',
     "More or less difference between dark and bright. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_GAMMA', 'Gamma',
     "Lifts or lowers the middle tones without washing out black or white (dark games: try +10 to +20). Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_SATURATION', 'Saturation',
     "Stronger or paler colours. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_WARMTH', 'Warmth',
     "Warmer (orange) or cooler (blue) colours - a CRT-era look is a little warm. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_SHADOWS', 'Shadows',
     "Lifts only the darkest parts (dark rooms, night) - or deepens them. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('PIC_HIGHLIGHTS', 'Highlights',
     "Holds back blown-out bright parts (skies, explosions) - or brightens them. Picture adjustment (v1.99u): 0 = the game's own picture; set per game here or live on the in-game menu, where Auto (the wand) suggests values from what is on screen. Only what you see changes - recordings and screenshots for the developer stay as the game drew them.",
     [('', "0 (the game's own, default)")] + [(str(v), ('+' if v > 0 else '') + str(v)) for v in range(-50, 51, 5) if v]),
    ('CLIP_PICTURE', 'Clips: picture',
     'Instant replays and clips made with your picture adjustments (brightness, contrast, gamma, saturation, warmth, '
     'shadows, highlights and Auto, as your screen shows them, or in the game\'s own colours. The picture filters (CRT TV, scanlines, ...) are '
     'not put into clips: they are made for your screen\'s size.',
     [('', 'as on your screen (default)'), ('original', "the game's own colours")]),
    ('VSYNC', 'Vsync',
     'Wait for the monitor before showing a frame, so no tear line crosses the picture. "adaptive" (v1.75d default) '
     'shows a late frame at once instead of waiting a whole refresh; "always" waits every time; "off" never waits '
     '(lowest delay, can tear).', [('', 'adaptive (default)'), ('1', 'always'), ('0', 'off')]),
    ('FULLSCREEN', 'Start in fullscreen',
     'The game opens filling the screen (F11 or the in-game menu switches back and forth).', [('', 'off (default)'), ('1', 'on')]),
    ('SCALING', 'Picture scaling',
     'How the picture fills the window: "fit" keeps its shape with black bars; "stretch" fills the whole window; '
     '"whole multiples" uses exact 2x / 3x sizes for perfectly even pixels (bigger black border).',
     [('', 'fit (default)'), ('stretch', 'stretch to the window'), ('integer', 'whole multiples (sharp)')]),
    ('SHOW_FPS', 'Frame-rate counter', 'Shows the frames per second in the top-left corner (the in-game menu switches it too).',
     [('', 'off (default)'), ('1', 'on')]),
    ('SOUND_METER', 'Sound delay meter',
     'v2.02c3: beside the frame rate, how much sound the game failed to make in the last second ("sound -120 ms/s"; green '
     'up to 40 ms, yellow up to 150, red above). When it climbs, the sound stutters - and the game\'s log says why '
     '(waiting for the drawing, another program taking the processor, or the game itself too slow).',
     [('', 'off (default)'), ('1', 'on')]),
    ('TITLE_BAR', 'Window title bar',
     'v2.01s: the game window has no Windows title bar - move the mouse to the top edge and a thin strip slides in with the '
     'game\'s name and minimise / maximise / close (drag it to move the window; double-click it to maximise); it also shows '
     'for a moment when a message arrives (a save state, a screenshot). The window\'s sides and bottom resize it. '
     '"Windows\' own" brings the usual title bar back.',
     [('', 'auto-hide strip (default)'), ('windows', "Windows' own")]),
    ('DISPLAY_INDEX', 'Monitor', 'Which monitor the game opens on.', [('', 'main monitor (default)'), ('2', 'monitor 2'), ('3', 'monitor 3')]),
    ('INGAME_MENU', 'In-game menu',
     'Esc or F1 (controller: hold Start, press Back) pauses the game and opens a menu: resume, volume, frame-rate '
     'counter, fullscreen, screenshot, mark for the developer, quit. "off" = Esc quits at once, the way before v1.49.',
     [('', 'on (default)'), ('0', 'off (Esc quits)')]),
    ('VOLUME', 'Volume', 'Game sound volume.', [('', '100 % (default)'), ('75', '75 %'), ('50', '50 %'), ('25', '25 %'), ('0', 'muted')]),
    ('MENU_SOUND', 'Menu sounds',
     'v2.01s: a soft harp in Sentinel\'s own menus while you play (hold Start, L + R + Z + Start): each move plays one of ten '
     'short harp runs in the same key, so moving around makes a little tune; a sparkle for Yes, a low note for Back. '
     'Made by Sentinel itself; only you hear it - never in recordings or clips.',
     [('', 'on (default)'), ('0', 'off')]),
    ('MENU_SOUND_VOL', 'Menu sound volume', 'v2.01s: how loud the menu harp is (with the game volume).',
     [('', '70 % (default)'), ('100', '100 %'), ('50', '50 %'), ('30', '30 %')]),
    ('AX_HQ', 'Clearer sound',
     'v1.74 sound engine: game sounds that change pitch are smoothed with a better filter - crisper highs, less hiss and '
     'less harshness on high-pitched sounds (most games that are not Nintendo\'s own). "off" = the original sound.',
     [('', 'off (default - original sound)'), ('1', 'on')]),
    ('SOUND_ENGINE', 'Sound engine',
     'v2.01r: Sentinel\'s own sound engine, written from scratch for Sentinel, is now the default for every game (the '
     'common mixer and the Zelda / Mario family) - replayed sessions of every game sounded byte-for-byte the same as with '
     'the old one. "the old one" stays for a while to compare by ear; tell the developer about any game where the two differ. '
     'A save state made with one engine plays its sound on that engine.',
     [('', "Sentinel's own (default)"), ('old', 'the old one')]),
    ('SURROUND', 'Surround sound',
     'v1.74 sound engine: the game\'s sound is decoded into 5.1 the way a Dolby Pro Logic II receiver does - voices in '
     'the middle go to the centre speaker, surround sounds to the rear speakers. Turn on the game\'s own "Dolby Pro Logic '
     'II" / "Surround" option too where it has one (Rogue Leader, Star Fox Assault ...). Needs a 5.1 or 7.1 sound '
     'setup; on stereo speakers or headphones it plays stereo as before. 7.1 (v1.74a) splits the rear sound into side '
     'and back speakers. 7.1.4 (v1.74c) adds four height speakers through Windows Spatial Sound - turn on "Dolby Atmos for home theater" in Windows\' speaker menu; without it Sentinel plays 7.1.', [('', 'off (default - stereo)'), ('1', '5.1'), ('71', '7.1'), ('714', '7.1.4 (height speakers)')]),

    ('HEADPHONES', 'Headphone surround', 'v1.74c: for headphones - the surround decode is folded into two ears, so sounds keep their direction (behind you, to the side). Use with headphones only; it replaces the speaker layout while on.', [('', 'off (default)'), ('1', 'on')]),
    ('MUSIC_VOL', 'Music', 'The game\'s music only (v1.75): streamed music and disc music. Its echo (reverb) stays; games that mix their own sound (Hot Pursuit 2) cannot split - the slider does nothing there.', _MIXPCT),
    ('VOICE_VOL', 'Voices', 'Spoken lines only (v1.75): streamed speech. Where a game builds its speech from the same sounds as its effects, it follows Effects.', _MIXPCT),
    ('SFX_VOL', 'Effects', 'Everything that is not music or speech (v1.75): engines, weapons, footsteps, menus.', _MIXPCT),
    ('MUSIC_UP', 'Music height', '7.1.4 height speakers only (v1.75a): how much of the music plays from the four height speakers instead of ear level, keeping its left / right. 100 % = the soundtrack from above, the game around you. Works where the music splits.', _UPPCT),
    ('SFX_UP', 'Effects height', '7.1.4 height speakers only (v1.75a): lifts the effects towards the ceiling. A little (10-30 %) makes the sound stage taller; all the way, you lose where sounds are around you.', _UPPCT),
    ('VOICE_UP', 'Voices height', '7.1.4 height speakers only (v1.75a): spoken lines towards the ceiling. Best left at 0 - dialogue sounds most natural at ear level.', _UPPCT),

    ('SPATIAL', 'Place sounds one by one', 'Surround only (5.1, 7.1, 7.1.4; v1.75b): every effect and voice comes from its own speaker at the direction the game gave it (left / right / behind), instead of all sounds sharing the decoded stereo. Music stays as before. Off = exactly the old sound. Games that mix their own sound (Hot Pursuit 2) or already speak Pro Logic II keep the decode.', [('', 'off (default)'), ('1', 'on')]),

    ('OBJECTS', 'Moving sound objects', '7.1.4 only, with "Place sounds one by one" (v1.83): each sound effect becomes its own sound object that your receiver places on your real speakers - between them as the sound moves - instead of being panned onto the 7.1.4 channels. Up to 16 at once; more go onto the channels as before. Off = the v1.82 placing.', [('', 'on (default)'), ('0', 'off')]),

    ('OBJECTS_LIFT', 'Objects follow height', '7.1.4 with "Moving sound objects" (v1.84): a sound with its own object rises with Effects height / Voices height - 30 % lifts it about a third of the way up - while keeping its direction. Off = moving objects stay at ear level whatever those sliders say (v1.83). Music height is not affected (music is never an object).', [('', 'on (default)'), ('0', 'off')]),
    ('SPATIAL_WIDE', 'Wider front', 'With "Place sounds one by one" (v1.75b): sounds the game pans fully left / right come from between your front and side speakers instead of the front pair - a wider stage for stereo games.', [('', 'off (default)'), ('1', 'on')]),

    ('ROOM_ECHO', 'Room echo around you', 'Surround only (5.1, 7.1, 7.1.4; v1.75c): the game\'s own room echo (its reverb) moves from the front speakers to the speakers around and above you - side and back speakers, and the ceiling in 7.1.4 - so the room you are in feels like the game\'s. The front speakers keep the dry sound. 0 % = exactly the old sound. Works in games whose sound engine has its own reverb (Rogue Leader, Star Fox Assault, NightFire ...); games without one are unchanged.', _FILLPCT),
    ('ROOM_ECHO_DB', 'Echo level', 'With "Room echo around you" (v1.75c): how loud the echo that moved is, -6 to +6 dB. Turn it up for a bigger room.', _ECHODB),
    ('FILL', 'Surround fill', 'For stereo games (v1.75a, any surround mode): sends more of the room - echo, reverb, wide sounds - to the rears and heights. Voices and the main action stay in front (not the same as the receiver\'s All Channel Stereo).', _FILLPCT),
    ('FADE', 'Fade', 'Front <-> rear, like a car stereo (v1.75a): one side down, the other up. Surround modes only.', _FADE),
    ('BALANCE', 'Balance', 'Left <-> right, like a car stereo (v1.75a) - handy when you sit off-centre.', _BAL),
    ('DIALOG', 'Dialogue boost', 'Lifts the voice range of what is mixed to the middle (where voices are), so lines are not drowned out by music.', [('', 'off (default)'), ('light', 'light'), ('strong', 'strong')]),
    ('LOUDNESS', 'Even out loudness', 'Some games are much louder than others: this slowly brings every game to a similar level (quiet moments stay quiet).', [('', 'off (default)'), ('1', 'on')]),
    ('LVL_HEIGHTS', 'Height speakers level', 'How loud the four height speakers are in 7.1.4 (added to their own levels below). Off = nothing goes up.', [('-40', 'off')] + [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_REARS', 'Rears level', 'How loud the surround / side / back speakers are (added to their own levels below).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('TONE_BASS', 'Bass', 'Tone control for this game\'s sound (a shelf below 200 Hz) - for games mixed thin or boomy.', [('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB')]),
    ('TONE_TREBLE', 'Treble', 'Tone control for this game\'s sound (a shelf above 4 kHz) - for games mixed dull or harsh.', [('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB')]),
    ('NIGHT', 'Night mode', 'Tames loud bangs and explosions while voices stay clear - for late-night playing.', [('', 'off (default)'), ('light', 'light'), ('strong', 'strong')]),
    ('LVL_FL', 'Front left', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_FR', 'Front right', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_FC', 'Centre', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_LFE', 'Subwoofer (LFE)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_BL', 'Surround left', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_BR', 'Surround right', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_SL', 'Side left (7.1)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_SR', 'Side right (7.1)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_TFL', 'Top front left (height)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_TFR', 'Top front right (height)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_TBL', 'Top rear left (height)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),
    ('LVL_TBR', 'Top rear right (height)', 'Speaker level, like your receiver\'s channel levels (the speaker test plays each speaker at its level).', [('-12', '-12 dB'), ('-11', '-11 dB'), ('-10', '-10 dB'), ('-9', '-9 dB'), ('-8', '-8 dB'), ('-7', '-7 dB'), ('-6', '-6 dB'), ('-5', '-5 dB'), ('-4', '-4 dB'), ('-3', '-3 dB'), ('-2', '-2 dB'), ('-1', '-1 dB'), ('', '0 dB (default)'), ('1', '+1 dB'), ('2', '+2 dB'), ('3', '+3 dB'), ('4', '+4 dB'), ('5', '+5 dB'), ('6', '+6 dB'), ('7', '+7 dB'), ('8', '+8 dB'), ('9', '+9 dB'), ('10', '+10 dB'), ('11', '+11 dB'), ('12', '+12 dB')]),

    ('RENDERER', 'Graphics API (experimental)',
     'Which way Sentinel talks to the graphics card. "Vulkan" is new (v1.77): AMD\'s Vulkan driver is much better than '
     'its OpenGL one, so it may run faster on AMD cards - the Speed test tells. Settings marked "OpenGL only" do '
     'nothing on Vulkan yet (the shader cache and pre-warm are being ported, v1.99 item D). If Vulkan cannot start on this PC the game '
     'uses OpenGL by itself; if a start with Vulkan crashes, the next start uses OpenGL and says why - pick Vulkan '
     'again here to try it again.', [('', 'OpenGL (default)'), ('vulkan', 'Vulkan (experimental)')]),
    ('SPECSHADERS', 'Shaders matched to each effect',
     'Each graphics effect the game uses gets its own small shader, built in the background (v1.46: much less work for '
     'the graphics card, most of all at 2x-4x). "off" = one big shader for everything, the way before v1.46.',
     [('', 'on (default)'), ('0', 'off')]),
    ('GPU_ASYNC_COPY', 'Non-blocking screen reads',
     'Small screen copies the game reads (Mario Kart\'s sun checks) no longer stop everything until the graphics card '
     'has finished (v1.46). "off" = the way before v1.46.', [('', 'on (default)'), ('0', 'off')]),
    ('GX_PE_ASYNC', 'Game waits for the graphics card',
     'v1.47: the game keeps working while the graphics card draws the last frame, and hears "finished" when the card '
     'really is (like the real console). "always (old)" = the game stops at the end of every frame until the card has '
     'drawn it - the way before v1.47 (Soul Calibur II ran 30-40 fps in fights that way).',
     [('', 'only when needed (default)'), ('0', 'always (old)')]),
    ('SPEC_WARMDRAW', 'Warm up new shaders',
     'v1.48a: each new graphics effect is drawn once, hidden, in the background, so the graphics driver finishes it before '
     'the game shows it (aimed at the stutter at Soul Calibur II\'s charge moves). "off" = the way before v1.48a.',
     [('', 'on (default)'), ('0', 'off')]),
    ('SPEC_BUILD', 'Shader building',
     'v1.59 (Melee stutter): who builds a new graphics effect\'s shader. "automatic" = the graphics driver\'s own '
     'parallel building when it offers it (no second connection to the driver that could hold up the picture), else a '
     'background thread. The Speed test compares them on your PC.',
     [('', 'automatic (default)'), ('thread', 'background thread (old)'), ('parallel', 'driver\'s parallel building'),
      ('inplace', 'between frames')]),
    ('SPEC_SWITCH', 'New effects switch over',
     'v1.59: when a graphics effect the game shows for the first time switches from the all-purpose shader to its own. '
     '"at loading screens" never stutters there, but until the next loading screen the slower all-purpose shader draws '
     'it (fewer frames per second on a slow card during a first visit).',
     [('', 'as soon as built (default)'), ('quiet', 'at loading screens')]),
    ('GLRING', 'Upload ring',
     'How 3D models are handed to the graphics card. v1.76: the fast way is the default - one big buffer instead of a '
     'new one for every object (about a third fewer graphics-driver calls). "old way" only for a comparison the developer '
     'asks for.', [('', 'fast (default)'), ('0', 'old way')]),
    ('GXSUBMIT', 'TEST: graphics driver thread (leave off)',
     'GX split step 1 (2026-11-09): the graphics driver\'s work moves to a second CPU thread, so the thread that '
     'turns the game\'s drawing commands into pictures does not wait for it (Twilight Princess Hyrule Field: ~13 ms of '
     'its 44 ms a frame were inside the driver). Same pictures either way. Off by default until it is measured on your '
     'PC - "on" for the comparison the developer asks for.', [('', 'off (default)'), ('1', 'on (test)')]),
    ('GLPERSIST', 'Upload ring: mapped once',
     'v1.76: the big buffer stays mapped the whole game (needs OpenGL 4.4, which nearly every card has). "map per '
     'object" only for a comparison the developer asks for.', [('', 'on (default)'), ('0', 'map per object')]),
    ('GLSAFE', 'AMD driver safety',
     'Extra care with the graphics driver that fixed streaks on AMD cards. Only for a comparison the developer asks for.',
     [('', 'on (default)'), ('0', 'off')]),
    ('LINES', 'Lines and points', 'Draw lines and points (map borders, effects). Only for a comparison the developer asks for.',
     [('', 'on (default)'), ('0', 'off')]),
    ('FOGRANGE', 'Fog range adjustment', 'Fog that gets thicker towards the screen sides. Only for a comparison the developer asks for.',
     [('', 'on (default)'), ('0', 'off')]),
    ('ARAM_8MB', 'Sound memory size (test)',
     'v1.52c: every game gets the real console\'s 16 MB of sound memory (before: 8 MB; Super Smash Bros. Melee needs 16). '
     '"8 MB (old)" = the way before v1.52c. Only for a comparison the developer asks for.',
     [('', '16 MB (default)'), ('1', '8 MB (old)')]),
    ('SI_OLD', 'Controller status (test)',
     'v1.52c: button presses are no longer lost on a fast PC (Super Smash Bros. Melee ignored A at its memory-card screen). '
     '"old" = the way before v1.52c, for a "controls worse since the update" comparison. Only for a comparison the developer asks for.',
     [('', 'new (default)'), ('1', 'old (before v1.52c)')]),
    ('CLOCK_ELASTIC', 'Smooth game clock',
     'When the PC hiccups, the game clock pauses and catches up gently instead of jumping. Only for a comparison the developer asks for.',
     [('', 'on (default)'), ('0', 'off')]),
    ('GPU_LATE_MS', 'Wait for a late graphics card (test)',
     'v1.52f: when the graphics side falls far behind (a hitch while a new area loads), the game clock waits for it '
     'instead of running on - Twilight Princess froze at its opening because it gave up on the graphics card. '
     '"off" = the way before v1.52f. Only for a comparison the developer asks for.', [('', 'on (default)'), ('0', 'off (before v1.52f)')]),
    ('CLOCK_JUMP', 'Clock after a long hiccup (test)',
     'v1.52f: after a PC hiccup longer than 0.2 s the game clock no longer jumps forward. "jump" = the way before v1.52f. '
     'Only for a comparison the developer asks for.', [('', 'no jump (default)'), ('1', 'jump (before v1.52f)')]),
    ('PLAY_SHOTS', 'Save play snapshots',
     'While you play, a picture of the screen is saved once a minute and shown on the game card (the newest 31; lock one '
     'to keep it). Off = no snapshots.', [('', 'on (default)'), ('0', 'off')]),
    ('BAR_GLOW', 'Glow in the black bars',
     'When the window is wider or taller than the game\'s picture, the black bars beside it glow softly in the colours at '
     'the picture\'s edges, live - like the Theatre\'s wall (v2.01t). Only the window: screenshots, clips and recordings '
     'never have it. Hold Start > Picture > "Glow in the bars" switches it while you play. Off: plain black bars.',
     [('', 'on (default)'), ('0', 'off')]),
    ('BAR_GLOW_BANDS', 'Glow in the game\'s own black bands',
     'Some games draw black bands at the top and bottom of their own picture (films, cutscenes, a wide view). On: once a '
     'band has stayed black for a second it glows too; the moment anything appears in it (a subtitle, the game\'s score) '
     'it is left alone. Off: only the window\'s own bars glow.', [('', 'on (default)'), ('0', 'off')]),
    ('BAR_GLOW_REACH', 'Bar glow: how far it reaches',
     'How far the glow spreads from the picture into the bars. 5 is the usual reach; 20 four times as far; 0 = no glow.',
     [('', '5 (default)'), ('2', '2'), ('3', '3'), ('8', '8'), ('10', '10 (double)'), ('15', '15'), ('20', '20 (four times)'), ('0', '0 (none)')]),
    ('BAR_GLOW_SAT', 'Bar glow: how strong',
     'How bright and coloured the glow is. 5 is the usual strength; 1 faint; 10 double.',
     [('', '5 (default)'), ('1', '1 (faint)'), ('3', '3'), ('7', '7'), ('10', '10 (double)')]),
    ('DISCOVER_IN_REPLAYS', 'Find textures and music while making instant replays',
     'The hidden replays that make your instant replays and clips replay play you kept anyway. On (v2.01t): they also note '
     'the textures and the disc files (music, movies) the game uses there that Sentinel has not seen yet - later levels '
     'too - for the HD textures and the Soundtrack / Movies lists. Known ones cost only a quick check, and after five '
     'replays in a row with nothing new the game counts as complete: only a quick look from then on, until something new '
     'shows up. Off: the replays only make the videos.', [('', 'on (default)'), ('0', 'off')]),
    ('AUTO_MARKS', 'Automatic marks for the developer',
     'While a session is recorded, Sentinel marks a moment by itself when the frame rate drops below 3/4 of the usual, '
     'the picture freezes, or the sound crackles - with that second\'s numbers (at most one every 20 s; not while loading).',
     [('', 'on (default)'), ('0', 'off')]),
    ('MARK_LRZ', 'L+R+Z+B marks a moment for the developer',
     'Hold L, R and Z and press B to mark a moment for the developer as "looks wrong" (or hold them and tap the D-pad: Up slowdown, '
     'Down looks wrong, Left sounds wrong, Right something happened). L, R and Z with Start opens the quick panel instead. '
     'On a GameCube controller by default - it has no Back button. While L, R and Z are held the game does not get B: '
     'turn it off for a game where that matters.',
     [('', 'GameCube controllers (default)'), ('1', 'every controller'), ('0', 'off')]),
    ('AUTO_RECORD', 'Keep my last sessions for the developer',
     'Every Play is recorded quietly and your last 3 sessions of this game are kept (at most 3 GB), so "Send to the developer" '
     'can send what just happened without pressing Record first. It does not slow the game; it only uses disk space. '
     'Off = only "Test session for the developer" records.', [('', 'on (default)'), ('0', 'off')]),
    ('RECORD_SHOTS', 'Pictures in recordings',
     'Recordings save a picture every 10 s and at every F8 mark for the developer.', [('', 'on (default)'), ('0', 'off')]),
    ('CLIP_LATEST', 'Auto replay (Latest clip)',
     'When you quit, the last minute of play is kept as the game card\'s "Latest" clip, with Jump back in from its start - '
     'replacing the one from before (under 30 s of play keeps the old one). Made after the game closes from the session\'s '
     'recording (no slowdown while playing; a hidden replay afterwards). Needs "Keep my last sessions for the developer" on.',
     [('', 'off (default)'), ('1', 'on')]),
    ('CLIP_WHEN', 'Make clips',
     'When the videos of your clips (F4 / Save a clip, Dash cam, Auto replay) are made. Ask me (default): when a game '
     'closes, your F4 clips are made and Sentinel asks about the instant replays (Dash cam, Auto replay) - make them now, '
     'later, or don\'t keep them, if nothing worth keeping happened. Right after the game closes: a hidden replay makes '
     'them all at once - you can browse the library meanwhile. Later: the game just closes; the clips wait (their '
     'recordings are kept) until you press "Make waiting clips" in the Library, whenever suits you.',
     [('', 'ask me about instant replays (default)'), ('now', 'right after the game closes'), ('later', 'later, when I press "Make waiting clips"')]),
    ('DASHCAM', 'Dash cam',
     'Keeps your play in 60-second clips, each with Jump back in: the last minutes of every session go into the dash cam '
     'slots one after another, round and round, never over a LOCKED slot (lock one to keep it - a locked one does not count against the minutes kept). Your F4 / "Save a clip" '
     'clips are separate and never touched. Made after the game closes in ONE hidden replay of the session\'s end (no '
     'slowdown while playing; roughly a minute of work per minute kept, afterwards - with Autosave on it starts from the last autosave before them, never the whole session). The choice = how many minutes (60-second clips) are kept. Needs "Keep my last sessions for the developer" on.',
     [('', 'off (default)'), ('2', '2 minutes (2 clips)'), ('3', '3 minutes'), ('5', '5 minutes'), ('10', '10 minutes'),
      ('15', '15 minutes'), ('20', '20 minutes')]),
    ('DASH_SNAP', 'Dash cam snapshots (preview)',
     'PREVIEW (v2.00u): with the dash cam on, Sentinel takes ONE snapshot a minute while you play and builds the instant '
     'replays from whole minutes - a Jump back in point every minute, and Join / joined replays. Still being tested in real '
     'games: leave it off unless the developer asks. Off: the dash cam works as before.',
     [('', 'off (default)'), ('1', 'on (preview)')]),
    ('STATE_SNAP_BG', 'Snapshots without the pause',
     'v2.00x: an autosave or dash cam snapshot while Sentinel records your play used to stop the game for about a third '
     'of a second (the file was written and read back). Now the game goes on from the copy in memory and the file is '
     'written in the background. Off = the old way, if a snapshot ever misbehaves.',
     [('', 'on (default)'), ('0', 'off (the old way)')]),
    ('DASH_PIECE_MIN', 'Instant replay length',
     'How long each dash cam instant replay is (v2.00u). The dash cam takes ONE snapshot a minute while you play; an '
     'instant replay is made of whole minutes, and each minute inside it is a point you can jump back in from - a '
     '2-minute replay has two (its start and its middle) and still costs only one snapshot a minute. Longer replays catch '
     'a whole moment in one video; the dash cam setting still says how many minutes are kept.',
     [('', '1 minute (default)'), ('2', '2 minutes'), ('3', '3 minutes'), ('5', '5 minutes')]),
    ('CLIP_PARALLEL', 'Clips made at once',
     'How many hidden replays make your Dash cam / Auto replay clips at the same time after the game closes. Each part of '
     'the recording (it starts again at every autosave) replays on its own, so with Autosave on, several minutes are made '
     'together. Auto = a quarter of your CPU threads (1-4). More is faster on a big CPU, but each one is a whole game '
     'running hidden.', [('', 'auto (default)'), ('1', '1 (one after another)'), ('2', '2'), ('4', '4'), ('8', '8')]),
]
KEYS = [s[0] for s in SETTINGS]


GROUPS = [('card', 'Recommended settings'), ('picture', 'Picture'), ('display', 'Display'), ('sound', 'Sound'), ('speakers', 'Speaker levels'), ('saves', 'Save states'), ('speed', 'Speed'), ('recording', 'Recording for the developer'),
          ('advanced', 'Advanced - only when the developer asks for a comparison')]
GROUP = {'PLAY_RECOMMENDED': 'card', 'PIC_AUTO': 'picture', 'PIC_AUTO_STRENGTH': 'picture', 'PIC_BRIGHTNESS': 'picture', 'PIC_CONTRAST': 'picture', 'PIC_GAMMA': 'picture', 'PIC_SATURATION': 'picture', 'PIC_WARMTH': 'picture', 'PIC_SHADOWS': 'picture', 'PIC_HIGHLIGHTS': 'picture', 'CLIP_PICTURE': 'picture', 'PICTURE_FILTER': 'picture', 'FILTER_STRENGTH': 'picture', 'WIDESCREEN': 'picture', 'HDTEX': 'picture', 'HDCOLLECT': 'picture', 'HDTEX_MB': 'picture', 'TEXMIPS': 'picture', 'ANISO': 'picture', 'GPU_SCALE': 'picture', 'VSYNC': 'display',
         'FULLSCREEN': 'display', 'SCALING': 'display', 'SHOW_FPS': 'display', 'SOUND_METER': 'display', 'DISPLAY_INDEX': 'display', 'INGAME_MENU': 'display',
         'VOLUME': 'sound', 'AX_HQ': 'sound', 'SURROUND': 'sound', 'LVL_HEIGHTS': 'sound', 'LVL_REARS': 'sound', 'TONE_BASS': 'sound', 'TONE_TREBLE': 'sound', 'NIGHT': 'sound', 'HEADPHONES': 'sound', 'DIALOG': 'sound', 'LOUDNESS': 'sound', 'MUSIC_VOL': 'sound', 'VOICE_VOL': 'sound', 'SFX_VOL': 'sound',
         'MUSIC_UP': 'sound', 'SFX_UP': 'sound', 'VOICE_UP': 'sound', 'FILL': 'sound', 'FADE': 'sound', 'BALANCE': 'sound', 'SPATIAL': 'sound', 'OBJECTS': 'sound', 'OBJECTS_LIFT': 'sound', 'SPATIAL_WIDE': 'sound', 'ROOM_ECHO': 'sound', 'ROOM_ECHO_DB': 'sound',
         'LVL_FL': 'speakers', 'LVL_FR': 'speakers', 'LVL_FC': 'speakers', 'LVL_LFE': 'speakers', 'LVL_BL': 'speakers', 'LVL_BR': 'speakers', 'LVL_SL': 'speakers', 'LVL_SR': 'speakers', 'LVL_TFL': 'speakers', 'LVL_TFR': 'speakers', 'LVL_TBL': 'speakers', 'LVL_TBR': 'speakers', 'PLAY_SHOTS': 'display', 'BAR_GLOW': 'display', 'BAR_GLOW_BANDS': 'display', 'BAR_GLOW_REACH': 'display', 'BAR_GLOW_SAT': 'display', 'CPU_TUNE': 'speed', 'GX_THREAD': 'speed', 'IDLE_SLEEP': 'speed', 'VTXTHREADS': 'speed', 'VTXCHUNK': 'speed', 'PEEK_LATE': 'speed', 'VK_COPY_NOWAIT': 'speed', 'VK_SUBMIT_THREAD': 'speed', 'VK_PRESENT_EARLY': 'speed', 'VTXCACHE': 'speed', 'TEXHASH_FAST': 'speed', 'CP_STATUS_NOWAIT': 'speed', 'CLOCK_CATCHUP': 'sound', 'AUDIO_CATCHUP': 'sound', 'AUDIO_SMOOTH': 'sound', 'AUDIO_WAITMIX': 'sound', 'XFB_TEX': 'display', 'DVD_SPEED_MBPS': 'speed', 'AUTOSAVE': 'saves', 'STATE_CARD': 'saves', 'AUTOSAVE1_MIN': 'saves', 'AUTOSAVE2_MIN': 'saves', 'REWIND': 'saves', 'RECORD_SHOTS': 'recording', 'AUTO_RECORD': 'recording', 'CLIP_LATEST': 'recording', 'CLIP_WHEN': 'recording', 'DASHCAM': 'recording', 'DASH_SNAP': 'recording', 'STATE_SNAP_BG': 'saves', 'DASH_PIECE_MIN': 'recording', 'CLIP_PARALLEL': 'recording', 'MARK_LRZ': 'recording', 'AUTO_MARKS': 'recording', 'DISCOVER_IN_REPLAYS': 'recording'}
DEFAULT = 'default'
ALL_FILE = 'all_games_env.json'





SOUND_TIMING = ('CLOCK_CATCHUP', 'AUDIO_CATCHUP', 'AUDIO_WAITMIX', 'AUDIO_SMOOTH')


def watched(key):
    ""


    for k, l, h, c in SETTINGS:
        if k == key:
            return GROUP.get(k) == 'speed' or l.startswith('TEST') or 'only for a comparison' in h.lower() or k in SOUND_TIMING
    return False


PARITY = os.path.join(ROOT, 'config', 'renderer_parity.json')
_parity = None


def renderers(key):
    ""
    global _parity
    if _parity is None:
        try:
            import json
            _parity = json.load(open(PARITY, encoding='utf-8')).get('keys', {})
        except (OSError, ValueError):
            _parity = {}
    return 'gl' if _parity.get(key, {}).get('status') in ('gl-api', 'vk-todo') else 'both'


def unusual(eff, rec=None):
    ""

    out = []
    for k, l, h, c in SETTINGS:
        v = (eff or {}).get(k, '')
        if v in ('', DEFAULT) or not watched(k):
            continue
        txt = dict(c).get(v, v)
        if (eff or {}).get('RENDERER') == 'vulkan' and renderers(k) == 'gl':
            txt += ' - does nothing on Vulkan'
        out.append((k, l, txt, (rec or {}).get(k) == v))
    return out


def unusual_text(eff, rec=None):
    ""
    u = unusual(eff, rec)
    return '; '.join(f'{l}: {t}' + (' (recommended for this game)' if r else '') for _k, l, t, r in u)


def as_json():
    return [{'key': k, 'label': l, 'help': h, 'group': GROUP.get(k, 'advanced'), 'renderers': renderers(k),
             'choices': [{'value': v, 'text': t} for v, t in c]} for k, l, h, c in SETTINGS]


def groups_json():
    return [{'id': i, 'label': l} for i, l in GROUPS]


def load_all(games_dir):
    ""
    try:
        import json
        import safefile
        e = safefile.read_json(os.path.join(games_dir, ALL_FILE))
        return {str(k): str(v) for k, v in e.items() if k in KEYS} if isinstance(e, dict) else {}
    except (OSError, ValueError):
        return {}


RECOMMENDED = os.path.join(ROOT, 'tools', 'gamedefaults.json')


def rec_entry(table, gid):
    ""

    gid = gid or ''
    ent = table.get(gid) or (table.get(gid[:4]) if len(gid) >= 4 else None) or {}
    return ent if isinstance(ent, dict) else {}


def recommended(game_dir):
    ""

    import json
    try:
        gid = json.load(open(os.path.join(game_dir, 'game.json'), encoding='utf-8')).get('id', '')
        allg = json.load(open(RECOMMENDED, encoding='utf-8'))
        ent = rec_entry(allg, gid)

        base = allg.get('*', {}).get('settings', {}) if isinstance(allg.get('*'), dict) else {}
        own = ent.get('settings', {}) if isinstance(ent, dict) else {}
        return {str(k): str(v) for k, v in {**base, **own}.items() if k in KEYS}
    except (OSError, ValueError, AttributeError):
        return {}


def recommended_why(game_dir):
    ""
    import json
    try:
        gid = json.load(open(os.path.join(game_dir, 'game.json'), encoding='utf-8')).get('id', '')
        allg = json.load(open(RECOMMENDED, encoding='utf-8'))
        out = {}
        for ent in (allg.get('*', {}), rec_entry(allg, gid)):
            if not isinstance(ent, dict):
                continue
            w, keys = ent.get('why', ''), [k for k in ent.get('settings', {}) if k in KEYS]
            out.update({k: str(w.get(k, '')) for k in keys} if isinstance(w, dict) else {k: str(w) for k in keys})
        return out
    except (OSError, ValueError, AttributeError):
        return {}


def effective(all_env, game_env, rec=None):
    ""



    e = {k: v for k, v in (all_env or {}).items() if k in KEYS and v not in ('', DEFAULT)}
    for k, v in (game_env or {}).items():
        if k == REC_SKIP:
            continue
        if k in KEYS and v == DEFAULT:
            e.pop(k, None)
        elif v != '':
            e[k] = v
    if recommended_on(game_env, all_env):
        skip = rec_skip(game_env)
        for k, v in (rec or {}).items():
            if k not in KEYS or k == 'PLAY_RECOMMENDED' or v == '' or k in skip:
                continue
            if v == DEFAULT:
                e.pop(k, None)
            else:
                e[k] = v
    return e


REC_SKIP = 'REC_SKIP'


def rec_skip(game_env):
    ""


    return {k.strip() for k in str((game_env or {}).get(REC_SKIP, '')).split(',') if k.strip()}


def with_rec_skip(game_env, keys):
    ""
    e = dict(game_env or {})
    sk = rec_skip(e) | {k for k in keys if k}
    if sk:
        e[REC_SKIP] = ','.join(sorted(sk))
    return e


def recommended_on(game_env, all_env=None):
    ""
    g = (game_env or {}).get('PLAY_RECOMMENDED', '')
    if g == DEFAULT:
        return True
    if g != '':
        return g != '0'
    return (all_env or {}).get('PLAY_RECOMMENDED', '') != '0'


def overrides_recommended(changes, rec):
    ""




    out = []
    for k, v in (changes or {}).items():
        v = '' if v is None else str(v)
        if k == 'PLAY_RECOMMENDED' or k not in (rec or {}) or v == '':
            continue
        if v != rec[k]:
            out.append(k)
    return out


def apply(env, changes, allow_default=False):
    ""

    e = dict(env)
    table = {k: [v for v, _ in c] for k, _, _, c in SETTINGS}
    for k, v in changes.items():
        v = '' if v is None else str(v)
        if k not in table:
            raise ValueError(f'unknown setting {k}')
        if v == DEFAULT and allow_default:
            e[k] = v
            continue
        if v not in table[k]:
            raise ValueError(f'{k}: unknown value {v!r}')
        if v == '':
            e.pop(k, None)
        else:
            e[k] = v
    return e


def check():
    notes = os.environ.get('NOTES', 'notes')
    p = os.path.join(notes, '14_TOOL_USAGE_GUIDE.md')
    if not os.path.exists(p):
        print('settings: SKIP (no notes 14)'); return 0
    t = open(p, encoding='utf-8').read()
    missing = [k for k in KEYS if not re.search(r'`' + k + r'=', t)]
    print('settings: ' + (f'FAIL keys not documented in notes 14: {", ".join(missing)}' if missing else
                          f'PASS ({len(KEYS)} panel settings, all documented env switches)'))
    return 1 if missing else 0


if __name__ == '__main__':
    import os as _o_, sys as _s_; _s_.path.insert(0, _o_.path.dirname(_o_.path.abspath(__file__)))
    import clierr as _ce_; _ce_.guard(__doc__)
    if '--check' in sys.argv:
        sys.exit(check())
    if len(sys.argv) > 1:
        sys.stderr.write(f'sentinel_settings.py: error: unexpected argument {sys.argv[1]} (see --help)\n'); sys.exit(2)
    for k, l, h, c in SETTINGS:
        print(f'{k:14s} {l:24s} ' + ' | '.join(f'{v or "-"}={t}' for v, t in c))
