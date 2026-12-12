# Can the result be reproduced without the layout reader?

The [submitted-format SV1 ZIP](../sv1/tt_submission.zip) contains the routed GDS. Its SHA-256 begins 2420f597. From that ZIP the [strip replay](strips.py) reads the 42,279 rectangles, checks the canonical order-independent digest and sweeps x events. Separate intervals that touch or overlap form a union. Only intervals with identical endpoints persist into the next x slab. The result contains 41,320 disjoint boxes, compared with 33,336 from the KLayout decomposition. The decompositions produce the same 11,541,434,675 nm² conductor area, 200,121,572 candidate origins, 10,973,464,775 nm² square union and row and column limits of 10,791,484,550 and 10,602,906,850 nm².

```sh
python3 -m manufacturing.density.strips
python3 -m unittest manufacturing.density.test_strips -v
python3 -m manufacturing.density.strips --sweep
```

The first two commands use the standard library. The last requires C++17 and repeats the full placement bound. This alternate path shares the small GDS parser and grid engine. The two decompositions are independent. A separate bounded code review also parsed the GDS, enumerated all interval lengths from 200 to 85,000, and tested separations of 415 and 420 nm. No contradiction was found. [The scope](plan.md) excludes arbitrary polygons, joined strips, redistribution of wiring and an assembled die.

The review identified missing coverage of binary GDS in the synthetic square tests. The new real-input strip replay and endpoint and overlap tests address this. The repeat on the integrated die still needs that die's physical design. Procedure and evidence are published in source. The local review packet references external materials, so only its identifiers accompany the published account.

| Local review record | SHA-256 |
|---|---|
| Reading | `a03bddb7423802297fd579d72afa77fa21025ab0339718ee6e8706480a56dec3` |
| Resolution | `f3b6c67bbd76f883af0311a905b83abdb53b3b0545737ecac6f0ee096dc2b6d2` |
