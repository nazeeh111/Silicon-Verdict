# Why the first rule failed

These diagnostics were designed after seeing the six nominal gaps. They are not a blind transfer test.

At 180 ps in the even group, the J stage contributes about +2.116 fJ per cycle and the output stage about −2.172 fJ. Both netlists have a full excursion on P in context 110. The other two stages do not cross half supply in either netlist. Yet the output has a roughly 10% excursion on POS and almost none on SOP. Further, J sees a different load than the output. Counting intermediate logic states is inadequate.

Keep the same six-nanosecond fixture. Repeat both numerical settings, 1.5 ps maximum step with trapezoidal integration and 0.75 ps with second-order Gear. On all four paired slots at 180 ps replace only the output capacitance by 1 fF or 32 fF. The working hypothesis is that lightening the output favors POS on the even workload and increasing it favors SOP. A partial pulse might instead charge almost a fixed amount at either load. Record both signs and the indifference band without choosing a load after the fact.

At 8 fF replace the schematic's zero area and perimeter defaults with diffusion footprints from the published cell layouts. Retain all transistor sizes, circuit connections and external loads. Check both 180 ps and 720 ps. The long-gap opposite choices are expected to survive. The narrow advantage at 180 ps may not. These are layout-informed cell simulations, with no extraction of internal metal, loading of additional neighbors or statistical model for manufacture. Rerun 180 ps with all geometry bins and a maximum step of 0.375 ps on the original circuit as a separate numerical check.
