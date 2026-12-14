**WIP:**

- improve: flythrough
	--> TAKE THE SIGNAL TOWER RAYS AS BASE AND USE THE SAME IDEA TO CREATE TUNNEL EFFECT!
	- [x] DONE: shipped as `flythrough2` = CANDIDATE-5 (V37 lineage): gate-seated
	  tunnel, hairline depth rings, fixed root (21.5, 5.0) + seat row 9, TRIPS-24
	  bursts, decel radius profile. Golden-verified 120/120 against the reviewed
	  reference GIF. KNOWN QUIRK (accepted by review): with a fixed root the
	  0.9px/frame x 5-frame burst cadence makes the lattice perfectly
	  self-similar, so the 120-frame loop decodes to 5 unique frames (0.33 s
	  tremble). Reviewed fixes for this (jittered geometric ladder V41b/V42,
	  spec-v2 V43) all looked worse per review; CANDIDATE-5 chosen on look.
	  A future ladder rework breaking self-similarity without changing the
	  look is the theoretically correct upgrade.
- Create some funny animations (WIP)
- [x] Improve text based animations by setting text length limits that make sense for each animation (DONE, VERIFIED)
	- [x] splitflap has no good limit set. text 'was geht' exceeded border.
        - [x] same for sparkle AND glitch
	- [x] sparkle could probably be solved by adding a marquee if text exceeds width? otherwise just a text limit that makes sense.
	> Resolution: no more mid-word cuts. splitflap/sparkle/glitch (and bounce)
	> keep ANY panel-scale text whole: center it when it fits, scroll/marquee it
	> (own blit path, word spacing at the wrap seam) when it doesn't; crop only
	> above the 5-panel/220px speed cap, and then at a word boundary. A
	> preflight block prints per-effect verdicts AND rate checks scaled to the
	> actual --frames before preview/flash: laps >3 px/frame (strobe) and
	> typing/lock-in >0.75 glyph/frame (flicker) each warn with the frame count
	> that would fix them. Phase timing was audited: all phases are f/n
	> fractions, so completion scales with any --frames.

**TODO:**

- [x] CREATE A ANIMATION THAT UTILIZED THE OFF-SCREEN - like a figure climbing into the view and soing sth funny (DONE: `peekaboo`)
	> A cute little robot (8x4 outline head, eyes, speaker mouth, antenna LED)
	> peeks in from all four sides/corners - left, top, right, bottom - bobbing
	> while a "hi" blinks beside it (2-col gap everywhere), then slides back
	> off-edge. Every entrance/exit is clipped by a panel edge = the off-screen
	> utilisation, and the subject is never fully gone, so no frame is blank.
	> LENGTH ACCOUNTING: all phases are fractions of n_frames, all blink/flash
	> cadences integer cycles per loop, and the loop offset is found per
	> --frames by an analytic seam-state search (both seam frames land in the
	> same peek block, stroke position and LED state -> seam delta 0).
	> Metrics: seam/med 1.00 (n=30), 1.20 (n=48), 0.00 (n=120); 0 blank;
	> sweep 20..480 all OK. NOTE: an earlier `climber` build (rope gag) was
	> reviewed and then DISCARDED by the user - the robot below replaced it,
	> and all future visual reviews go to the user directly (no review agents).

- [x] CREATE A "o LIVE" animation (DONE: `live`)
	> Classic REC state: ~7px filled dot blinking left (integer cycles/loop =
	> one 15-frame beat = real-time 1s at the device's 15fps, seam phase
	> searched so both loop-point frames share a blink state = delta 0),
	> static 5x7 "LIVE" banner right (cols 15-37), layout centered cols 5-37.
- Make it SHIPPING FRIENDLY
	- create readme
	- redo the setup related stuff (venv, requirements txt, flasher and its requirements, ...)
	- create preview gifs for all anims
- Create some "short story" animations
- More emojis
- More animations with custom text
- add rocket animation
- add satellite animation
- ADD VERTICAL HEART BEAT WITH RIPPLES ANIMATION
- ADD FLASH VIA ANDROID OTG SUPPORT
- ADD WEB VERSION / WEBUSB


**HARD ONES:**

- Check all animation speeds for device speed modes (15fps) - any too fast/too slow for the range of speed modes? --> optimal: original gif speed gives room to make it slow and fast using 1-8
- Add lowercase letter support (probably no good idea for letters like q, g, etc)
- new attempt at wave4d animation.




Now.. regarding the flythrough animation we tried to improve yesterday. (but we kinda failed)

after I saw your new "signal" animation the outgoing signals clicked with me. they could probably be used for a tunnel effect too. create a new separate flythrough animation that uses this approach. obviously it must be adjusted (like, smaller gaps between the "rays"/"signals", centered, ...). IF it helps with creating the tunnel effect, feel free to play around with where the tunnel is centered to (for ex. like in the original signal animation where the rays start at the center top)
