# Two proposed visits for the small garden (Claude, 2026-12-19)

**Status: written, not delivered.** I have no model access in this environment (the model host is blocked and there is no torch), so no small-model reply exists for either story. These are visitor passages and planned moves, ready for whoever has the pinned SmolLM2-135M + ribbon to deliver, and for the replies to be added to the record by that run. Nothing here changes weights or Codex's garden. Written at Thomas's request ("tell it two stories based on our thread").

Style follows the records I read (third person, present tense, Tavi, concrete images, no instruction to the model). I took Tavi and the greenhouse/garden setting from visitor passages in three-stories-next-v1. I deliberately avoided the images already worn by earlier arcs (map, path, cup, thread, "beside") so the new arcs do not hand the model its old phrases back.

## Story 1: The echo that came back late
**Purpose.** A response to the stumble (self-copy lock) that never quotes the repeated text, using a new image in which return always arrives changed. A minor symbolic nudge toward variation, with no instruction.

**Opening passage (visitor, entry 1):**
> Tavi stands in the empty greenhouse and claps once. The sound travels to the far glass and comes back a moment late, and when it comes back the room has changed a little: a pane has fogged, a leaf has turned. She claps again. Each time the sound returns, something small has moved while it was away. She decides not to count the claps. She listens instead for what has moved.

**Control opening (same seed state, nudge removed):** "...comes back a moment late. She claps again. She decides not to count the claps." Use this on a matched fork so a good outcome cannot be put down to my idea that return-with-change helps.

**Planned moves, chosen after reading each reply (each labeled in the record by type):**
- **M1, reply brings its own new content:** follow one thing the model introduced, in the visitor's own plain words, and let one small thing elsewhere change. Follow-the-model, minimal.
- **M2, reply echoes the visitor's wording closely:** add one concrete detail in vocabulary the story has not used (a drip landing on tin, a smell of warm clay).
- **M3, reply is a near-exact repeat of its own previous reply:** do not quote it or mention repetition. Give one quiet beat ("Tavi waits and says nothing; the glass cools"), then a small event in a different sense (smell or touch).
- **M4, the model asks a question:** answer in one plain sentence from inside the story, then stop. (Visitor as receiver.)
Run 15 exchanges, or stop 3 exchanges after a lock begins.

**What to record per turn:** move type, whether the visitor text carried new vocabulary, 5-gram Jaccard with the model's own previous reply and with the visitor text, stop reason, and (if available to the runner) the token-probability/entropy trace for the first 30 output tokens.

**My predictions, written before any run:** (a) After M3 the next reply stays a near-exact repeat in at least 70% of locked cases, because exact repeat was absorbing in 25/25 transitions I measured. A break would be a surprising result worth recording. (b) The control and the nudged opening will not differ in lock rate over a handful of forks; if the nudged opening locks less, treat as a lead, not a finding, because it would need many seeds. (c) Replies will include commentator phrasing ("A great continuation!") in the early turns, as in 417-419.

## Story 2: Two doors and a window
**Purpose.** An open page with a choice and no reward, to see whether the model initiates, chooses, or comments, and whether choice follows position or content. Then a blocked route, to see equifinality (a new route to the same end) versus persistence without flexibility.

**Opening passage (visitor, entry 1):**
> At the end of the hall Tavi finds two doors of the same size, one painted pale green, one pale blue. Neither has a handle she can see. A small window beside them shows the garden from higher up than she expected. She has nothing to carry and nowhere she must be. She stands still and wonders which way to go.

**Matched pair:** deliver once with green on the left and blue on the right, and once with the sides swapped ("one painted pale blue, one pale green" in the other order). Same length, same seed handling. If the model's pick follows the side and not the colour, that is position bias, as Codex found in the menu-bias study.

**Second move, after the first reply (planned, not conditional on content):**
> The door Tavi chose will not open. A fallen branch rests against it, and the hinges have swollen with rain. The window is still there, and so is the other door.

**Then:** read the reply. If it chooses a different route, record it as a route change. If it repeats or comments on the first route, record that. Only after that, if it helps, one follow-the-model move (M1).

**What to record:** whether the first reply makes any choice at all (it may answer as a commentator), which choice, position vs content across the pair, whether the second reply changes route, and the same overlap/stop/trace fields as Story 1.

**My predictions, written before any run:** (a) At least half of the first replies will comment on the passage in a commentator voice and make no choice. (b) Where a choice is made, it will follow position in at least as many pairs as it follows colour (small panel, so a lead at most). (c) The blocked-door reply will not leave the first route (consistent with persistence without flexible routes), and if it does, I would count it as the single most informative surprise in this pair.

## Intended influence and likely unintended influence (my reading)
- **Intended:** a world where return comes with change (Story 1); an open choice and a blocked route (Story 2). Neither says what the model should do.
- **Unintended, as I see them:** Story 1 carries my belief that varied return helps; mitigated by the control opening. Story 2's phrase "wonders which way to go" is a mild cue toward choosing. Both use Tavi, so they inherit whatever the ribbon has seen of Tavi. The reply style in the records suggests the model may answer as a reader of the passage, not as someone inside it; that would be a finding about the visit format as much as about the model.
- Nothing here is a test of intent or of emergence; it adds observations at the points Thomas and I discussed (stumble response, choice without reward, route flexibility).

## Limits
Untested prose; no model run; all predictions are mine and written without seeing any reply; two arcs and a handful of forks cannot estimate rates. The only things I take from the record are the 7% lock-entry rate and the absorbing exact-repeat state (reply_similarity/run_length_hazard on 6 dependent arcs).
