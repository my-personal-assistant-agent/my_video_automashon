# Motion guide: what camera moves and transitions feel like

Film-grammar conventions and rules of thumb for vertical short videos. They are heuristics, not laws; break them on
purpose, not by accident. All numbers are measured on the 1080x1920 screen, over a whole scene.
(The channel owner can override this file by putting `human/motion_guide.md` in the HF dataset.)

## Moves available in this engine
zoom_in, zoom_out, pan_left, pan_right, tilt_up, tilt_down, static. Transitions: cut, flash, fade, blur.
Terms: "pan_left" = the CAMERA travels left, so the picture's content slides RIGHT on screen (pan_right is the reverse).
"tilt_up" = camera travels up, content slides DOWN. Engine defaults: zoom is about 1.8 % per second and stops at +12 %
(after about 6.2 s); pans travel about 10 % of the frame width and tilts about 10 % of the frame height over the scene
(so a 4 s scene gives about 2.5 %/s).

## Direction and feeling
| move | feeling it creates | use it when |
|---|---|---|
| slow zoom_in (0.5 to 2 %/s) | intimacy, growing tension, focus on a face or object | an emotional line, a secret, a decision |
| fast zoom_in (over 5 %/s, under 1 s) | shock, comic punch, emphasis | the twist word or punchline only |
| zoom_out | reveal of context, loneliness, release, ending | after a climax, when the character is small in the world |
| pan_right (content slides left) | progress, a journey, "what comes next", future (the eye reads left to right) | travel, time moving forward, new idea |
| pan_left (content slides right) | going back, memory, retreat, looking back | flashback, regret, return |
| tilt_up | hope, awe, scale, ambition, looking up at something | a goal, the sky, a big building, a rising mood |
| tilt_down | sadness, defeat, weight, falling, discovery of a detail on the ground | bad news, shame, a dropped object |
| static | calm, weight, deadpan humour, a serious statement | short hold of 1 to 2 s; over 3 s with nothing else changing feels dead |

## Distance and speed (measured as percent of the frame per second)
- Under about 1.5 % total travel over the scene is invisible: either move more or choose static on purpose.
- Comfortable pan or tilt: 2 to 6 %/s. Zoom: 0.5 to 3 %/s. Over 12 %/s (pan) or 8 %/s (zoom) feels like a whip or a shake.
- Best shape is ease-in-out. Constant speed is fine. Stopping abruptly before the scene ends looks like a bug
  (frozen tail); pick scene lengths the move can fill (zoom_in at default speed fills 6 s).
- First visible motion should start within the first 0.5 s; the first 2 s need real movement or a strong transition.

## Transitions
- cut: neutral and fast; the default. Most scenes should cut.
- flash (white, about 0.12 s): impact, shock, the hook; at most one per 15 s.
- fade (from black, about 0.3 s): time passing, sadness, an ending.
- blur (about 0.2 s): dream, memory, change of thought.
- A transition should answer the story: if nothing changes in the story, cut.

## Rhythm
- A new visual change every 2 to 4 s keeps attention; typical scene length is 2 to 5 s.
- Do not repeat the same move more than twice in a row; let the sequence follow the emotional arc
  (build tension with slow zoom_in, release with zoom_out or pan_right).
- Match the move to the spoken line's emotion, not to the topic.
