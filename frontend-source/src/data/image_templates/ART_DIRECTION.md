# Template art direction (D1)

Every Explore and Templates card is a real render from the bundled FLUX model, made with the same prompt the
template sends when someone uses it (`imaging.compose_prompt` with the template's `style` and `preview_subject`).
`tools/template_art_direction.py` holds the style blocks and subjects; `tools/make_template_thumbs.py` renders, checks
and encodes the cards.

## Rules

1. **One subject per card, all different.** Each template has its own `preview_subject` (36 subjects for 36 cards).
   A card must show what the style does, so its subject suits it: macro subjects for felted wool, interiors for
   interior design, a single product for packaging. No lighthouses (they were on every old card).
2. **Sentences, not tag lists.** A style block is one or two natural sentences with `{subject}`. FLUX.2 Klein follows
   descriptions; keyword piles cause clutter.
3. **No lettering in the artwork.** Diffusion text comes out as gibberish. Text templates (book cover, flyer,
   infographic, logo, poster, video thumbnail, website hero) ask for an empty area where the text goes, and the
   `preview_text` is set as a real type layer afterwards (C7). Every other template, including the tarot card, says
   "no lettering" and the QA step rejects any readable or pseudo text.
4. **People: one natural face.** People templates ask for "one person", add `extra faces, duplicate person,
   deformed hands` to the negative, and the QA step rejects extra or distorted faces. The photo booth template is a
   single frame now; a four-frame strip duplicates the person by design and fails that rule.
5. **Light and palette.** Soft, motivated light; one focal point; a palette that reads at 160 px. Dark-on-dark and
   white-on-white cards fail at thumbnail size.
6. **Quality bar.** Cards are rendered at the Quality · 2K tier (native ~1 MP, then the refine pass to ~2048 px),
   encoded as WebP q88 at 512, 1024 and 2048 px. The app shows the size that matches the card's display size and
   screen DPR (C4).

## QA (D5)

Each candidate is shown to the local Qwen3-VL model, which answers four questions: is there any text or
letter-like marks; what is the main subject; does it match the style; are there deformed hands, extra faces or
broken anatomy. A card passes only with no text, a matching subject and style, and no defects. Up to six seeds are
tried per card; every attempt is logged in `docs/parity/marathon-20261118/thumbnails_qa.md`.
