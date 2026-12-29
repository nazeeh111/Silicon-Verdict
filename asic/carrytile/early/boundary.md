# A separate Metal2 boundary trial

One of the four detached fill proposals in the [27a check](process.md) retained a single Metal2 density marker. Retain the first result. Apply the [previous perimeter procedure](../encoded/layout/edge-plan.md) to Neural first at bypass stage 108 only. This is an exploratory geometry check. It uses no timing data to select fill.

Keep every wire, the original GDS and fill on every other layer fixed. Use the three 420, 210 and 105 nm starting distances, the same line solver and the same sequence of weighted selections on the 5 nm grid. Search 420 down to 105 nm inclusive. Check every rectangle after each step. Maintain 420 nm separation between islands and all wires inside the macro. The independent variable is distance to the layout edge. Use 10,961,425,440 nm² as the target. Report every failure and success. Select the largest tested setback reaching that area. If there is no success, keep the final failure.

Test the four resulting neighborhoods in all sixteen ordered pairs, eight abutting directions and four relative reflections. Record all conflicts and any extra distance required. This checks Metal2 interactions inside this panel only. It does not qualify an arbitrary neighboring module.

Record the selected geometry by hash before the separate layout and device check. Repeat the original standalone decks on the resulting candidate and unmodified drawing. Compare the extraction of the same bare GDS with its prior bytes. Retain all warnings and first-attempt markers. Keep original timing and integrated-carrier approval separate. **HOLD for fabrication.**
