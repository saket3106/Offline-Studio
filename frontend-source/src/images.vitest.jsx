import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { IMAGE_TEMPLATES, IMAGE_ASPECTS, ImagesPage, ImageTemplateStrip, fillTemplate, groupImagesByDate, imageKind, imageRequestText } from "./images.jsx";

describe("image template registry (brief §8.3)", () => {
  it("ships at least 36 original templates with the documented schema", () => {
    expect(IMAGE_TEMPLATES.length).toBeGreaterThanOrEqual(36);
    const ids = new Set();
    for (const t of IMAGE_TEMPLATES) {
      expect(ids.has(t.id)).toBe(false); ids.add(t.id);
      expect(["explore", "templates"]).toContain(t.tab);
      expect(["people", "art", "design", "scenes"]).toContain(t.category);
      expect(IMAGE_ASPECTS.map(a => a.ratio)).toContain(t.aspect);
      expect(["standard", "detailed", "high", "extreme"]).toContain(t.detail);
      expect(t.slots.find(s => s.key === "subject")?.required).toBe(true);
      // Every slot the prompt names is declared, and every declared slot is used.
      const used = [...t.prompt.matchAll(/\{(\w+)\}/g)].map(m => m[1]);
      expect(new Set(used)).toEqual(new Set(t.slots.map(s => s.key)));
      for (const key of ["requires_photo", "reference_strength", "negative", "steps", "guidance", "tags"]) expect(t).toHaveProperty(key);
    }
  });

  it("names no brands, franchises or living artists", () => {
    const text = JSON.stringify(IMAGE_TEMPLATES).toLowerCase();
    for (const word of ["chatgpt", "openai", "polaroid", "disney", "pixar", "ghibli", "lego", "marvel", "pokemon", "in the style of"]) expect(text).not.toContain(word);
  });
});

describe("prompt building", () => {
  const poster = IMAGE_TEMPLATES.find(t => t.id === "poster-bold-type");
  it("fills slots and drops an empty optional clause cleanly", () => {
    expect(fillTemplate(poster, { subject: "a jazz night", text: "LIVE" })).toContain('reading "LIVE"');
    const plain = fillTemplate(poster, { subject: "a jazz night" });
    expect(plain).not.toMatch(/\{|"|reading/);
    expect(plain.startsWith("a jazz night, bold graphic poster, flat colour blocks")).toBe(true);
  });
  it("produces the same request form Image Studio sends, naming only the shape above Standard", () => {
    expect(imageRequestText({ text: "a lighthouse", aspect: "3:4" })).toBe("Create a 768x1024 image of a lighthouse");
    expect(imageRequestText({ text: "a lighthouse", aspect: "16:9", level: "high" })).toBe("Create a landscape image of a lighthouse");
    expect(imageRequestText({ text: "  ", aspect: "1:1" })).toBe("");
    const watercolour = IMAGE_TEMPLATES.find(t => t.id === "watercolour");
    expect(imageRequestText({ text: "a fox", style: watercolour, aspect: "4:3" })).toBe("Create a 1024x768 image of a fox in loose watercolour, soft bleeding edges, visible paper texture, light washes with a few crisp details");
  });
});

describe("My images helpers", () => {
  it("groups by Today / Yesterday / This week / month and classifies kinds", () => {
    const now = new Date(2026, 10, 18, 12).getTime();
    const s = ms => (now - ms) / 1000;
    const groups = groupImagesByDate([{ id: 1, created: s(3600e3) }, { id: 2, created: s(26 * 3600e3) }, { id: 3, created: s(4 * 86400e3) }, { id: 4, created: s(60 * 86400e3) }], now);
    expect(groups.map(g => g.label).slice(0, 3)).toEqual(["Today", "Yesterday", "This week"]);
    expect(groups).toHaveLength(4);
    expect(imageKind({})).toBe("generated");
    expect(imageKind({ parentId: 4, operation: "edit" })).toBe("edited");
    expect(imageKind({ operation: "upscale" })).toBe("upscaled");
  });
});

describe("Images page", () => {
  it("generates from the pinned composer with the chosen style and aspect", () => {
    const onGenerate = vi.fn();
    render(<ImagesPage onGenerate={onGenerate} />);
    expect(screen.getByRole("heading", { name: "Images" })).toBeTruthy();
    fireEvent.click(screen.getByTitle(/^Watercolour/));
    expect(screen.getByLabelText("Remove style Watercolour")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Describe a new image"), { target: { value: "a fox" } });
    fireEvent.click(screen.getByRole("radio", { name: "1:1" }));
    fireEvent.click(screen.getByLabelText("Generate image"));
    expect(onGenerate).toHaveBeenCalledTimes(1);
    const [prompt, options] = onGenerate.mock.calls[0];
    expect(prompt).toBe("Create a 768x768 image of a fox in loose watercolour, soft bleeding edges, visible paper texture, light washes with a few crisp details");
    expect(options).toEqual({ seed: null, negative: "blurry, low quality, watermark, distorted" });
  });

  it("does not generate while busy or empty, and lists my images by date", () => {
    const onGenerate = vi.fn(), onPreview = vi.fn();
    const created = Date.now() / 1000;
    render(<ImagesPage busy onGenerate={onGenerate} onPreview={onPreview} images={[{ id: 1, path: "C:\\x\\a.png", thumbnail: "C:\\x\\a.thumb.png", userPrompt: "a red kite", created }]} />);
    fireEvent.change(screen.getByLabelText("Describe a new image"), { target: { value: "a fox" } });
    fireEvent.click(screen.getByLabelText("Generate image"));
    expect(onGenerate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("tab", { name: "My images" }));
    expect(screen.getByRole("heading", { name: "Today" })).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Search my images"), { target: { value: "zebra" } });
    expect(screen.getByText("No image matches.")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Search my images"), { target: { value: "kite" } });
    fireEvent.click(screen.getByTitle("a red kite"));
    expect(onPreview).toHaveBeenCalledWith("C:\\x\\a.png", undefined);
  });

  it("offers Upload a photo first in Explore, carrying the chosen style", () => {
    const onUploadPhoto = vi.fn();
    render(<ImagesPage onUploadPhoto={onUploadPhoto} />);
    const tiles = screen.getAllByRole("listitem");
    expect(tiles[0].textContent).toContain("Upload a photo");
    fireEvent.click(screen.getByTitle(/^Pencil sketch/));
    fireEvent.click(screen.getByText("Upload a photo"));
    expect(onUploadPhoto).toHaveBeenCalledWith(expect.stringContaining("graphite pencil sketch of the photo"));
  });
});

describe("composer strip (brief §8.2)", () => {
  it("switches Explore / Templates, picks a card and closes on Esc", () => {
    const onPick = vi.fn(), onClose = vi.fn();
    render(<ImageTemplateStrip onPick={onPick} onClose={onClose} />);
    fireEvent.click(screen.getByRole("tab", { name: "Templates" }));
    fireEvent.click(screen.getByTitle(/^Bold poster/));
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ id: "poster-bold-type" }));
    fireEvent.keyDown(screen.getByRole("region", { name: "Image styles" }), { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
  });
});
