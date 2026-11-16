---
name: Seat Freak — Record Store Index
description: Approved Record Store Index system used by the React demo and original HTML toolkit.
colors:
  blue: "#2346EA"
  orange: "#FF794A"
  paper: "#F2F3EE"
  ink: "#202222"
  muted: "#5B625C"
  line: "#CBD0C7"
  white: "#FFFFFF"
  blue-hover: "#1937C6"
  orange-hover: "#FF926C"
  outline-hover: "#E1E4DD"
typography:
  display:
    {
      fontFamily: "Barlow Condensed, sans-serif",
      fontSize: "clamp(70px, 7.4vw, 96px)",
      fontWeight: 700,
      lineHeight: 0.88,
      letterSpacing: "-0.035em",
    }
  headline:
    {
      fontFamily: "Barlow Condensed, sans-serif",
      fontSize: "clamp(40px, 4vw, 64px)",
      fontWeight: 700,
      lineHeight: 1.02,
      letterSpacing: "-0.025em",
    }
  title:
    {
      fontFamily: "Barlow Condensed, sans-serif",
      fontSize: "30px",
      fontWeight: 700,
      lineHeight: 1.1,
      letterSpacing: "-0.025em",
    }
  body:
    {
      fontFamily: "Barlow, sans-serif",
      fontSize: "16px",
      fontWeight: 400,
      lineHeight: 1.55,
    }
  label: { fontFamily: "Barlow, sans-serif", fontSize: "13px", fontWeight: 400 }
rounded:
  status: "4px"
  tab: "5px"
  control: "6px"
  artwork: "8px"
  panel: "12px"
spacing:
  xs: "8px"
  sm: "12px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  grid: "48px"
  gutter: "64px"
  section: "88px"
components:
  button-primary:
    {
      backgroundColor: "{colors.blue}",
      textColor: "{colors.white}",
      rounded: "{rounded.control}",
      padding: "13px 18px",
    }
  button-primary-hover: { backgroundColor: "{colors.blue-hover}" }
  button-emphasis:
    {
      backgroundColor: "{colors.orange}",
      textColor: "{colors.ink}",
      rounded: "{rounded.control}",
      padding: "13px 18px",
    }
  button-emphasis-hover: { backgroundColor: "{colors.orange-hover}" }
  button-outline:
    {
      backgroundColor: "transparent",
      textColor: "{colors.ink}",
      rounded: "{rounded.control}",
      padding: "13px 18px",
    }
  button-outline-hover: { backgroundColor: "{colors.outline-hover}" }
  field:
    {
      backgroundColor: "{colors.white}",
      textColor: "{colors.ink}",
      rounded: "{rounded.control}",
      padding: "10px 12px",
    }
  comparison-sheet:
    {
      backgroundColor: "{colors.paper}",
      textColor: "{colors.ink}",
      rounded: "{rounded.panel}",
      padding: "30px",
    }
---

# Design System: Seat Freak

## Overview

**Creative North Star: "Record Store Index"**
A curated record catalog gives Seat Freak its confident, sociable voice: condensed headlines, flat color fields, and deliberately aligned prices. Expressive discovery leads into quieter, precise comparison and checkout controls.
This approved direction is implemented in `frontend/`, with the original HTML study retained at `docs/design/brand-toolkit.html`. The React demo uses fictional fixtures and has no backend connection. Fonts are local; event artwork uses type and CSS.
**Key Characteristics:**

- Assertive condensed display type beside calm interface text.
- Electric blue and hot orange against pale paper and dark ink.
- Flat panels, aligned prices, and explicit interactive states.

## Colors

The palette combines concert-poster energy with a readable catalog foundation. Frontmatter contains normative values; secondary specimen colors remain local to the prototype.

### Primary

- **Electric blue:** Hero field, primary actions, selected sellers, and active progress tabs.

### Secondary

- **Hot orange:** Emphasis action, brand band, admission-style confirmation, and visible focus ring. Pair orange fills with ink text.

### Neutral

- **Off white:** Main canvas and comparison sheets.
- **Almost black:** Reading text and dark identity specimens.
- **Muted gray-green:** Supporting labels and captions.
- **Catalog line:** Dividers and neutral strokes.
- **White:** Input and receipt surfaces; text on blue actions.
  **The Price Clarity Rule.** Keep comparable prices aligned, show currency and unit context, and distinguish selected sellers beyond color.

## Typography

**Display Font:** Barlow Condensed Bold (sans-serif fallback).
**Body Font:** Barlow Regular (sans-serif fallback).
Local files are `frontend/src/assets/fonts/BarlowCondensed-Bold.ttf` and `frontend/src/assets/fonts/Barlow-Regular.ttf`; use the bundled fonts with swap loading. Display type carries the volume; regular interface text carries dates, labels, and monetary detail. Prices use tabular numerals.
The frontmatter records the original type hierarchy. React uses contextual fixed sizes: the hero is 96px on desktop, 80px at tablet widths, and 86px on mobile. Product headings are smaller; narrow poster variants reduce type to fit. Keep the two-word wordmark stacked and tightly set.
**The Fit Before Volume Rule.** Preserve readable, complete event titles in narrow artwork; check the longest title at mobile width before increasing display size.

## Layout

The React app centers a 1440px container with 64px horizontal gutters. Gutters become 32px up to 1100px and 22px up to 760px. Stable scrollbar space and fixed header columns prevent route changes from moving navigation. A viewport-height flex shell pushes the footer down on short pages.
Detail and checkout grids collapse at 760px. Discovery changes from three columns to two, then one below 450px. Event posters have compact checkout variants; prices remain unbroken. The original HTML study retains its earlier specimen layout.

## Elevation & Depth

No shadows. Tonal fields, neutral dividers, and pale comparison sheets establish depth. The orange receipt appears on its own route with a brief reveal. Reduced-motion preferences disable animation and transitions.

## Shapes

Restrained rounded panels contain the catalog: panels and receipts use the panel radius, artwork uses the artwork radius, and buttons and fields use the control radius. Status labels and tabs use smaller corners. Seller rows are separated by thin rules; the confirmation code uses a dashed ticket divider.

## Components

### Buttons

Direct and compact. Primary actions use blue and white; emphasis uses orange and ink; outline actions use an ink stroke. Hover colors are extracted in frontmatter. Standard buttons have a 44px minimum height; compact specimen controls use 40px. Focus is a 3px orange outline offset by 4px; disabled buttons reduce opacity to 0.45 and show an unavailable cursor.

### Cards / Containers

Comparison sheets use paper on the blue hero. White receipts sit on paper. Panels avoid shadows, with internal padding ranging from 20px on narrow screens to 40px in the main prototype.

### Inputs / Fields

Visible labels, white backgrounds, gray-green strokes, and a 46px minimum height. Fields share the orange focus outline; radio inputs use blue accent color. Search, seller choice, and quantity change the local prototype state.

### Navigation

Stacked wordmark with simple text links; hover underlines links. The active progress tab uses blue and white. Mobile navigation shortens, and progress tabs distribute across the available width.

### Status and State Controls

Small tinted status labels mark demo content. State selectors use a dark selected fill and expose pressed state; previews include loading, empty, error, and success treatments.

### Seller Comparison and Admission Receipt

Rows compose the shadcn radio group with a seller description and tabular price. Each row has a 12px radius, a reserved 1px border, and internal padding; selection adds a blue border and pale blue fill without changing dimensions. Selecting a seller carries its listing into checkout and updates the total. Confirmation becomes an orange ticket with a separated demo code. Keep fictional-event and simulated-order labels visible.

## Do's and Don'ts

### Do:

- **Do** use the bundled Barlow pairing and tabular price numerals.
- **Do** preserve visible keyboard focus, semantic labels, and reduced-motion behavior.
- **Do** check narrow artwork against the longest event title.
- **Do** label illustrative prices and simulated checkout clearly.

### Don't:

- **Don't** add shadows to the flat catalog panels.
- **Don't** communicate seller selection through color alone.
- **Don't** treat toolkit interactions as connected payments or production integration.
