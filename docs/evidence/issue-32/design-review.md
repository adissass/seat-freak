# Design review — primary booking UI (#32)

The extension follows the approved Record Store Index direction in PRODUCT.md and DESIGN.md. It uses the existing Barlow typography, paper/ink foundation, cobalt actions and selection states, flat rounded panels, and shared Button component. Booking selection and account views reuse the existing container, section-heading and text treatments; the mobile views stack the selection and quote.

## Evidence checked

- [Desktop assigned-seat selection](01-assigned-selection-desktop.png): labelled availability and selection states, aligned prices and a cobalt primary action.
- [Desktop confirmation](03-confirmation-desktop.png): orange/ink admission-style panel, dashed divider and explicit simulated-admission label.
- [Mobile GA hold](06-ga-hold-mobile.png) and [mobile movie selection](07-movie-selection-mobile.png): stacked layouts, readable totals and visible simulated-payment language.
- [Evidence README](README.md): provenance and links to all seven real-API Playwright captures, including hold, account and cancellation states. The captures use synthetic accounts, generated inventory and simulated transactions; no generated artwork was added.

The reviewer marked the corrected confirmation-panel finding resolved and returned **ship** for that scored fix. This is not a verdict on every state, accessibility, functional correctness, or the entire change. This document records the supplied evidence and visual inspection; it does not report a new browser or test run.

DESIGN.md contains stale implementation prose: its overview describes the React demo as having no backend connection, and its component section says search, seller choice and quantity change local prototype state. PRODUCT.md distinguishes the connected API mode from the standalone demo. DESIGN.md was preserved for this ordinary extension.
