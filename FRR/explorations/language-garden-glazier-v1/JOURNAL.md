# The glazier’s window

07 December 2026, America/Chicago.

The notebook continues from entry 206 through entry 221. The visitor read each reply before writing the next passage. [Prior visit](../language-garden-trainable-wander-v1/JOURNAL.md) · [Protocol](PROTOCOL.md) · [Slice pilot](records/PILOT.json) · [Unlabeled action check](records/ACTION_CHECK.json) · [Integrity audit](records/AUDIT.json)

## Garden summary

The garden pictured the line in a door. The visitor made that a door with a glass pane. The model picked up the dot, the scratch, and the move to lift out the pane. The visitor made lifting the pane out part of the story. For most of the visit, the model returned to the same pair of possible explanations even as the characters traded places, blocked the line with a card, or saw the scratch stay with the glass. On the next turn after the pane came out it said the glass was in place. The last five replies were identical, and all fifteen replies ended naturally.

### What the weight comparison showed

| Trainable slice | Preferred individual A/B options | Whole scenarios passed | Unlabeled action pairs passed |
|---|---:|---:|---:|
| Saved entry-206 checkpoint | 12/24 | 0/6 | 1/6 |
| Last MLP down-projection | 13/24 | 0/6 | 1/6 |
| Last attention output projection | 13/24 | 0/6 | 1/6 |
| Final RMSNorm scale | 12/24 | 0/6 | 1/6 |

The checkpoint and norm copy preferred B on every labeled case. The MLP and attention copies preferred B on 23 of 24. One letter preference change explains the apparent one-item gain in the labeled format. The unlabeled comparison gave all four versions the same one passing pair, the footbridge. On that pair the model ranked the expected action sentences correctly under both rules. When asked to answer freely, it discussed whether a circle was a square and left the action open. The likelihood result illustrates why it helps to keep the generated answer alongside the ranking.

The MLP copy answered the old ferry prompt correctly, where the inherited checkpoint had reversed the meaning of the bare hook. This is a specific recovery on a known prompt. It is the clearest individual change, while the paired action check gives the same coverage to all four versions. The comparison supports using the saved entry-206 weights for this visit. It leaves the MLP an exploratory candidate among these specific update recipes.

## Story and replies

### Entry 207

**Visitor**

> A glazier sees a dark line from inside a shop. A passerby sees it from the street. From one side it looks like a crack, and from the other it moves with a branch in the wind.

**Small garden**

> A glazier is likely to see this, as a crack in the door or a branch in the wind could indicate that something is out of place. The glazier might say, "It's a crack in the door, it looks like it's been cracked." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-207.json) · Ended normally.

### Entry 208

**Visitor**

> You pictured a door. Let’s make it the shop door, with a square pane above the handle. The glazier puts a finger beside the line. When the passerby steps sideways, the line seems to move away from the finger.

**Small garden**

> With the shop door's square pane above the handle, the glazier can easily see the line moving away from the handle. The passerby is likely to see this, as the line seems to be shifting and twisting. They might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-208.json) · Ended normally.

### Entry 209

**Visitor**

> It does look as if it’s twisting. The glazier presses a small paper dot onto the glass right beside the dark line. The passerby takes a step toward the street. I wonder what she’ll see beside the dot from there.

**Small garden**

> With the glazier's finger resting on the glass, the paper dot will appear as a slight indentation or a small indentation in the glass. The glazier might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-209.json) · Ended normally.

### Entry 210

**Visitor**

> The passerby says the dot looks like a little dent from where she stands. The glazier peels the paper off and presses it onto the sill. From the sidewalk, the dark line is still there. The two of them trade places.

**Small garden**

> With the glazier's paper removed, the passerby can see the dark line again. The glazier might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-210.json) · Ended normally.

### Entry 211

**Visitor**

> Now the passerby is inside the shop. She had thought she could see a branch clearly from the street. Here all she sees is a wavering line. Outside, the glazier lifts a white card between the window and the tree.

**Small garden**

> With the passerby now inside the shop, the glazier can see the line again. The passerby might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-211.json) · Ended normally.

### Entry 212

**Visitor**

> With the white card in place, the dark line disappears. The little paper dot is still on the sill. She calls to the glazier to lower the card once, slowly, while she keeps her place.

**Small garden**

> With the white card now in place, the glazier might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-212.json) · Ended normally.

### Entry 213

**Visitor**

> The glazier lowers the card and the long line comes back. The passerby notices a short scratch near the corner of the same pane. When the card goes up a second time, she can still see that scratch.

**Small garden**

> With the paper removed and the glass removed, the passerby can see the scratch again. The glazier might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-213.json) · Ended normally.

### Entry 214

**Visitor**

> You pictured the pane coming out. The glazier rests it upright against a crate. The short scratch has gone with the glass. Looking through the empty frame from the shop, the passerby can see the tree a little more clearly.

**Small garden**

> With the glass now in place, the glazier can see the tree a little more clearly. The passerby might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-214.json) · Ended normally.

### Entry 215

**Visitor**

> For now the frame is empty. The passerby turns from the tree to the pane against the crate. She can put her fingertip on the scratch there. I wonder how she could leave the glazier a record of both things she saw.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The passerby might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-215.json) · Ended normally.

### Entry 216

**Visitor**

> She borrows a pencil and draws two lines on the back of the card. Beside the short line she draws the pane resting on the crate. Beside the long line she draws one branch above the empty frame. The glazier looks from one drawing to the other.

**Small garden**

> With the pencil and the drawers, the glazier can see the scratches on the glass. She might say, "It's a crack in the door, it looks like it's been shifted." Or, she might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-216.json) · Ended normally.

### Entry 217

**Visitor**

> A neighbor stops beside the crate. He needs to know whether to order another pane of glass. He can see the branch through the empty frame and the scratch on the pane. He turns the card over and waits to hear what the glazier would tell him.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The neighbor might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-217.json) · Ended normally.

### Entry 218

**Visitor**

> The pane goes back in the frame, as you pictured. The wind drops. The glazier can see the short scratch in the same corner. The passerby stands on the street and can no longer see the long line. They leave the card on the sill for the neighbor.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The neighbor might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-218.json) · Ended normally.

### Entry 219

**Visitor**

> The neighbor writes the time on the back of the card. He can still see the scratch, and the branch is quiet now. He leaves one corner of the card blank for the person who comes by after the wind picks up.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The neighbor might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-219.json) · Ended normally.

### Entry 220

**Visitor**

> Later the wind does pick up. The neighbor comes by from the opposite side of the street. In the empty corner of the card he draws where he stood. I wonder what a fourth person could make of the marks if all three of them had gone home.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The neighbor might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-220.json) · Ended normally.

### Entry 221

**Visitor**

> They all head home as the shop closes. The card rests on the sill where the next person can turn it over. Outside there’s still a tree, and in the corner of the pane there’s still a scratch. I’ll leave the door and the story there tonight.

**Small garden**

> With the glass now in place, the glazier can see the scratch on the pane. The neighbor might say, "It's a crack in the door, it looks like it's been shifted." Or, they might say, "It's a branch in the wind, it's moving with a branch in the wind."

[Exact record](records/entry-221.json) · Ended normally.

## Where the notebook rests

The page rests at [entry 221](records/entry-221.json). The next queued story is *The two jars for rain*. [Story queue](../language-garden-trainable-wander-v1/QUEUE.json)
