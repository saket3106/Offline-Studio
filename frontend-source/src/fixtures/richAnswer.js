// Dev-only sample answer for the ?mock UI: send "mock:rich" to stream it. It exercises every block the answer
// renderer draws (headings, lists, a table, a flow diagram, a sequence diagram, math, code, a quote and a link).
export const RICH_ANSWER = `A video encoder compresses raw frames into a small bitstream; a decoder turns that bitstream back into frames you can watch.

## 1. How encoding works

Encoders remove two kinds of redundancy:

- **Spatial:** detail inside one frame that the eye barely notices.
- **Temporal:** parts that stay the same from one frame to the next.

### 1.1 The encoding pipeline

\`\`\`mermaid
flowchart TD
  A["Raw frames"] --> B["Split into blocks"]
  B --> C["Predict from earlier frames"]
  C --> D["Transform and quantize"]
  D --> E["Entropy coding"]
  E --> F["Compressed bitstream"]
\`\`\`

## 2. Codec comparison

| Codec | Year | Efficiency vs H.264 | Typical use |
|---|---|---|---|
| H.264 / AVC | 2003 | baseline | Video calls, most web video |
| H.265 / HEVC | 2013 | about 50% smaller files | 4K streaming, phone cameras |
| AV1 | 2018 | about 30% smaller than HEVC | YouTube, Netflix, open web |

## 3. Playback, step by step

\`\`\`mermaid
sequenceDiagram
  participant App
  participant Decoder
  participant Screen
  App->>Decoder: Compressed packet
  Decoder->>Decoder: Inverse transform
  Decoder-->>Screen: Decoded frame
\`\`\`

The bit rate needed scales roughly with resolution and frame rate:

$$
R \\approx W \\times H \\times f \\times b
$$

where $W \\times H$ is the frame size, $f$ the frame rate and $b$ the bits per pixel.

## 4. Try it yourself

\`\`\`bash
ffmpeg -i input.mov -c:v libx265 -crf 26 output.mp4
\`\`\`

> **Tip:** a lower CRF means better quality and a bigger file.

## Key takeaways

1. Encoding removes redundancy; decoding rebuilds the frames.
2. Newer codecs (HEVC, AV1) give the same quality at a lower bit rate.
3. Hardware decoders in GPUs and phones make playback efficient.

Read more in the [AV1 overview](https://aomedia.org/av1/).
`;

// "mock:diagrams": harder layouts (branches, labelled and looping edges, left-to-right, a mind map, an unsupported type).
export const DIAGRAM_GALLERY = `Here is how a request is handled:

\`\`\`mermaid
flowchart TD
  U([User question]) --> R{Needs current info?}
  R -->|Yes| S[Search the web]
  R -->|No| L[Answer from the local model]
  S --> F[Read top sources]
  F --> C[Write answer with citations]
  L --> C
  C --> V{Citations verified?}
  V -- no --> S
  V -- yes --> D([Show answer])
\`\`\`

Left to right, with a database and a dotted link:

\`\`\`mermaid
graph LR
  App[Desktop app] --> API[Local server]
  API --> DB[(Chat history)]
  API -.-> Web[Search provider]
  API ==> GPU[[GPU model]]
\`\`\`

\`\`\`mermaid
mindmap
  root((Video codecs))
    Older
      MPEG-2
      H.264
    Newer
      HEVC
      AV1
      VVC
\`\`\`

\`\`\`mermaid
sequenceDiagram
  autonumber
  actor U as You
  participant S as Offline Studio
  participant W as Web
  U->>S: Ask a question
  alt needs current info
    S->>W: Search
    W-->>S: Results
  else known topic
    S->>S: Answer locally
  end
  Note over U,S: The answer streams in
  S-->>U: Answer with sources
\`\`\`

\`\`\`mermaid
pie title Share
  "A" : 40
  "B" : 60
\`\`\`
`;
