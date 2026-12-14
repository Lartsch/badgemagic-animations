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
- Improve text based animations by setting text length limits that make sense for each animation (WIP, VERIFY)
	- splitflap has no good limit set. text 'was geht' exceeded border.
        - same for sparkle AND glitch
	- sparkle could probably be solved by adding a marquee if text exceeds width? otherwise just a text limit that makes sense.

**TODO:**

- CREATE A ANIMATION THAT UTILIZED THE OFF-SCREEN - like a figure climbing into the view and soing sth funny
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
