# art-lane/ — non-ratified theme candidates

Themes preserved here are **not** members of the collection. They do not appear in
`themes/tokens.json`, they are not emitted into `exports/ts-tokens.css`, and they
carry no brand ratification.

They exist so an app can adopt one **deliberately**, with its status and open
questions visible instead of buried in an archived branch.

| Candidate | Status | Why it is kept |
|---|---|---|
| `easel-paper/` | candidate — not ratified | The art-based apps (SwatchPad, ArtJournal) may want a sketchbook/paper voice; the collection itself has no paper lane |

## Rules for candidates

- Never present a candidate as a numbered collection theme, in the README theme
  table, in the theme library artefact, or on the website.
- A candidate may ship a `.terminal` profile (so the export set is complete) and
  a token definition, but **not** a Hermes skin — a skin implies "installable
  theme", which is a ratified-theme property.
- Adoption by an app is per-app and deliberate; promoting a candidate to a
  ratified theme goes through TungstenSkylark Studios (as Brassworks did) and
  moves the token into `themes/tokens.json`.
- Every candidate records: provenance, contrast measurements, and any open
  question that a ratification would have to settle (e.g. typography).
