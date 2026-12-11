# Sixteen turns around a square

The pasted Z₄ example labels the four states North, East, South, and West. We checked all sixteen combinations of a starting direction and a step count from zero through three. Route A adds the state and step count modulo four, then writes the result on the fixed compass.

| Route B | Reference for local behavior | Differences from Route A |
|---|---|---:|
| Original story wrapper | Decode both labels, use the same modulo-four addition as Route A, then encode | 0/16 |
| Direct clockwise walk | Follow the explicit clockwise successor from the starting compass point | 0/16 |
| Direct counterclockwise walk, copied count | Follow the explicit counterclockwise successor the given number of times | 8/16 |
| Direct counterclockwise walk, translated count | Use the counterclockwise walk with count `(-steps) % 4` | 0/16 |

The wrapper commutes by construction because decoding reverses the encoding and both routes run the same operation. The direct walk advances from label to label with an explicit successor map. It uses the successor map as its own implementation. With the same clockwise convention it agrees with Route A across the full table.

The two direct walks are each correct on **16/16** cases under their respective local conventions. Copying the count into the counterclockwise walk produces different shared compass outcomes for every one-step and three-step case. For example, from North one clockwise step goes to East and one counterclockwise step goes to West. Translating one clockwise step into three counterclockwise steps restores East. The original step number was complete under either local convention. The disagreement comes from the convention-dependent meaning of keeping that number fixed. Both routes use explicit deterministic rules. [All sixteen cases](WEAVE_CHECK.json)

## Accuracy and disagreement

For two route outputs $A(x)$ and $B(x)$ with the same reference $T(x)$, whenever the routes disagree at least one differs from the reference. Averaging the per-case inequality over the same cases gives

$$
\Pr(A\ne B) \le \Pr(A\ne T) + \Pr(B\ne T).
$$

With a metric on the outputs, the triangle inequality gives the corresponding bound on mean route distance. Thus, if both routes have at least 95% accuracy on the same canonical target and cases, they can disagree on at most 10%. In this square, the 16/16 local scores use different targets. On the common clockwise target, the copied-count counterclockwise route has eight errors and Route A has none. The 8/16 disagreement meets the bound exactly.

A large defect flags a mismatch between paths. The square shows that correcting a translation convention can remove it, and the wrapper shows that agreement can come from shared implementation. Even two routes that both always answer North agree on all sixteen cases while each misses twelve. To diagnose a lost distinction or a learned shortcut, we need an independently stated target and a comparison that changes the suspected cause. The exact table establishes the result for these compass conventions. [Reproduction script](weave_check.py)
