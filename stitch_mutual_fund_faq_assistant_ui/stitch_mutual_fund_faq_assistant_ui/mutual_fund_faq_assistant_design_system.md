---
name: "Private-Bank Financial FAQ"
description: "A calm, high-trust financial FAQ design system built on warm stone surfaces, deep ink navy typography, restrained teal accents, and hairline-bordered white cards."
---

## Overview

This design system powers the **Mutual Fund FAQ Assistant**, a facts-only support tool for 13 HDFC Mutual Fund Direct Growth schemes and official statement-download steps. The visual tone is closer to a private-bank help desk than a consumer chatbot: composed, legible, and free of decorative clutter.

- **Style:** Minimalist, hairline-bordered editorial utility.
- **Audience:** Mutual fund investors seeking quick, verifiable factual answers without investment advice, charts, or sales pressure.
- **Strict Constraints:** No neon colors, no purple gradients, no glassmorphism (`backdrop-blur`), no illustrations of coins or rising charts, no stock photos, and no inline scripts.

## Colors

Warm stone and soft ivory (`#FBF9F4`) form the canvas, letting clean white cards (`#FFFFFF`) sit forward with hairline borders (`#D6D3CB`). Deep ink navy (`#132238`) anchors all primary reading text, while restrained teal (`#0B5E5E`) marks interactive actions, links, and focus rings. Muted amber and muted brick are reserved strictly for warning and error states.

```yaml
colors:
  warning: "#8C5800"
  on-warning: "#FFFFFF"
  warning-container: "#FEF6E4"
  on-warning-container: "#5C3800"
  warning-border: "#E6D0A3"
  light:
    primary: "#0B5E5E"
    on-primary: "#FFFFFF"
    primary-container: "#E4F1F0"
    on-primary-container: "#063D3D"
    secondary: "#4A5A6E"
    on-secondary: "#FFFFFF"
    secondary-container: "#ECEAE4"
    on-secondary-container: "#1E2D40"
    error: "#9B342C"
    on-error: "#FFFFFF"
    error-container: "#FDF1F0"
    on-error-container: "#6E201A"
    background: "#FBF9F4"
    on-background: "#132238"
    surface: "#FBF9F4"
    surface-dim: "#E8E5DD"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F5F2EB"
    surface-container: "#EFECE4"
    surface-container-high: "#E8E5DC"
    surface-container-highest: "#DFDCD2"
    on-surface: "#132238"
    surface-variant: "#E6ECEB"
    on-surface-variant: "#465466"
    outline: "#697586"
    outline-variant: "#D5D2CA"
    inverse-surface: "#132238"
    inverse-on-surface: "#FBF9F4"
```

## Typography

**Schibsted Grotesk** gives headings a crisp, authoritative presence without decorative flair. **Reddit Sans** handles all body copy, scheme names, and controls with open counters and comfortable legibility—enforcing a 16px minimum for primary reading text on mobile. **Spline Sans Mono** is reserved for dates, character counters, and tabular metadata.

```yaml
typography:
  headline-lg:
    fontFamily: "Schibsted Grotesk"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.4px
  headline-lg-mobile:
    fontFamily: "Schibsted Grotesk"
    fontSize: 22px
    fontWeight: 600
    lineHeight: 28px
    letterSpacing: -0.3px
  headline-md:
    fontFamily: "Schibsted Grotesk"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.2px
  headline-md-mobile:
    fontFamily: "Schibsted Grotesk"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.2px
  title-md:
    fontFamily: "Schibsted Grotesk"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Reddit Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 25px
    letterSpacing: 0px
  body-md:
    fontFamily: "Reddit Sans"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-md-mobile:
    fontFamily: "Reddit Sans"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Reddit Sans"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Reddit Sans"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0.2px
```

## Layout & Spacing

Desktop uses a centered **Fixed-Max-Width Shell** (`max-w-[960px]`) inside a full-height (`min-h-screen`) viewport with a sticky top bar, a scrollable conversation middle, and a sticky bottom composer. Mobile (`375px+`) uses a full-width stacked layout with safe-area padding, a pinned top disclaimer, wrapping tappable example chips, and a stacked composer where the input sits above a full-width `Send` button. All spacing follows a strict 4px/8px grid.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 32px
  page-margin: 24px
  page-margin-mobile: 16px
```

## Elevation & Depth

Hierarchy relies on **tonal surface contrast and hairline borders** (`1px solid outline-variant`) paired with a very light ambient shadow (`0 1px 2px rgba(19, 34, 56, 0.04)`) on primary white cards. Never use heavy drop shadows, thick accent stripes, or `backdrop-blur` glassmorphism. Interactive focus rings use a crisp `2px` offset ring in `primary` (`#0B5E5E`).

## Shapes

Cards, composer containers, and alert panels use a consistent `16px` (`lg`) radius, while inner chips, inputs, and buttons step down to `10px` (`md`) or `8px` (`DEFAULT`) so nested corners stay optically concentric.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 10px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are understated and strictly limited to color, border, and opacity changes (`120ms ease-out`). Loading states use a quiet, steady indicator without bouncing or pulsing theatrics. All motion respects `prefers-reduced-motion`.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone:** Calm, factual, neutral, and concise—never promotional or conversational fluff.
- **Rules:** Assistant replies are capped at 3 sentences, include exactly one verifiable source link (indicating a new tab), and end with `Last updated from sources: 31 Dec 2026`.
- **Safety:** Never echo user-entered PAN, Aadhaar, OTP, phone numbers, or other PII in the UI. Always keep `Facts-only. No investment advice.` visible, even on config failure.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Alert** → `@components/alert.html` — `alert-info`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
