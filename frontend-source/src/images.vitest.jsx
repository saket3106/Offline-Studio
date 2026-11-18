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

describe("template thumbnails", () => {
  it("has a locally rendered preview for every template, small enough to inline", async () => {
    const thumbs = (await import("./imageThumbs.js")).default;
    for (const t of IMAGE_TEMPLATES) {
      expect(thumbs[t.id], t.id).toMatch(/^data:image\/webp;base64,/);
      expect(thumbs[t.id].length, t.id).toBeLessThan(60000);
    }
  });
});

describe("image editor (brief §8.5)", () => {
  const fakeContext = () => {
    const calls = [];
    const ctx = new Proxy({ calls, getImageData: (x, y, w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData() {} }, {
      get: (t, k) => (k in t ? t[k] : (...a) => calls.push([k, ...a])),
      set: (t, k, v) => { calls.push(["set", k, v]); return true; },
    });
    return ctx;
  };

  it("draws white strokes on black at any output size", async () => {
    const { drawMask } = await import("./images.jsx");
    const ctx = fakeContext();
    const canvas = { getContext: () => ctx };
    drawMask(canvas, [{ erase: false, r: 0.05, points: [[0.5, 0.5], [0.6, 0.5]] }, { erase: true, r: 0.02, points: [[0.55, 0.5]] }], 200, 100);
    expect(canvas.width).toBe(200); expect(canvas.height).toBe(100);
    const sets = ctx.calls.filter(c => c[0] === "set").map(c => [c[1], c[2]]);
    expect(sets[0]).toEqual(["fillStyle", "#000"]);
    expect(sets).toContainEqual(["strokeStyle", "#fff"]);
    expect(sets).toContainEqual(["lineWidth", 20]);
    expect(ctx.calls.find(c => c[0] === "lineTo")).toEqual(["lineTo", 120, 50]);
    const [, x, y, r] = ctx.calls.find(c => c[0] === "arc");
    expect(x).toBeCloseTo(110); expect(y).toBeCloseTo(50); expect(r).toBeCloseTo(4);
  });

  it("needs a painted area and an instruction before Select & edit applies, then sends the mask", async () => {
    const { ImageEditor } = await import("./images.jsx");
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(() => fakeContext());
    const toDataURL = vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue("data:image/png;base64,AAAA");
    const onApply = vi.fn();
    render(<ImageEditor image={{ id: "img1", path: "C:/x/a.png" }} onApply={onApply} onClose={() => {}} />);
    const img = screen.getByAltText("Image being edited");
    Object.defineProperty(img, "naturalWidth", { value: 4000 }); Object.defineProperty(img, "naturalHeight", { value: 2000 });
    fireEvent.load(img);
    fireEvent.change(screen.getByLabelText("Edit instruction"), { target: { value: "a red door" } });
    expect(screen.getByLabelText("Apply edit").disabled).toBe(true);   // nothing painted yet
    const mask = screen.getByLabelText("Selection");
    mask.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 200 });
    fireEvent.pointerDown(mask, { clientX: 100, clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(mask, { clientX: 140, clientY: 100, pointerId: 1 });
    fireEvent.pointerUp(mask, { pointerId: 1 });
    expect(screen.getByLabelText("Apply edit").disabled).toBe(false);
    fireEvent.click(screen.getByLabelText("Apply edit"));
    expect(onApply).toHaveBeenCalledWith({ kind: "region", prompt: "a red door", mask: "data:image/png;base64,AAAA", feather: 4 });
    getContext.mockRestore(); toDataURL.mockRestore();
  });

  it("survives 200 strokes (P0 crash on the second stroke) with undo/redo and bounded memory", async () => {
    const { ImageEditor } = await import("./images.jsx");
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(() => fakeContext());
    const errors = []; const onErr = e => errors.push(e); window.addEventListener("error", onErr);
    render(<ImageEditor image={{ id: "img1", path: "C:/x/a.png" }} onApply={() => {}} onClose={() => {}} />);
    const img = screen.getByAltText("Image being edited");
    Object.defineProperty(img, "naturalWidth", { value: 1024 }); Object.defineProperty(img, "naturalHeight", { value: 1024 });
    fireEvent.load(img);
    const mask = screen.getByLabelText("Selection");
    mask.getBoundingClientRect = () => ({ left: 0, top: 0, width: 400, height: 400 });
    const before = process.memoryUsage().heapUsed;
    for (let s = 0; s < 200; s++) {
      fireEvent.pointerDown(mask, { clientX: s % 400, clientY: 10, pointerId: 1 });
      for (let m = 0; m < 12; m++) fireEvent.pointerMove(mask, { clientX: (s + m * 7) % 400, clientY: 10 + m * 9, pointerId: 1 });
      // pointer-up and a late move in the same tick: the old code appended null here and the next draw threw
      fireEvent.pointerUp(mask, { pointerId: 1 }); fireEvent.pointerMove(mask, { clientX: 5, clientY: 5, pointerId: 1 });
    }
    await new Promise(r => setTimeout(r, 40));
    expect(errors).toEqual([]);
    expect(process.memoryUsage().heapUsed - before).toBeLessThan(64 * 1024 * 1024);
    expect(screen.getByLabelText("Undo stroke").disabled).toBe(false);
    expect(screen.getByLabelText("Redo stroke").disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Undo stroke"));
    expect(screen.getByLabelText("Redo stroke").disabled).toBe(false);
    fireEvent.click(screen.getByLabelText("Redo stroke"));
    expect(screen.getByLabelText("Redo stroke").disabled).toBe(true);
    window.removeEventListener("error", onErr); getContext.mockRestore();
  });

  it("edits the whole image without a selection, and closes on Esc", async () => {
    const { ImageEditor } = await import("./images.jsx");
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(() => fakeContext());
    const onApply = vi.fn(), onClose = vi.fn();
    render(<ImageEditor image={{ id: "img1", path: "C:/x/a.png" }} onApply={onApply} onClose={onClose} />);
    fireEvent.click(screen.getByRole("tab", { name: "Edit whole image" }));
    fireEvent.change(screen.getByLabelText("Edit instruction"), { target: { value: "make it winter" } });
    fireEvent.click(screen.getByLabelText("Apply edit"));
    expect(onApply).toHaveBeenCalledWith({ kind: "whole", prompt: "make it winter" });
    fireEvent.keyDown(screen.getByRole("dialog", { name: "Edit image" }), { key: "Escape" });
    expect(onClose).toHaveBeenCalled();
    getContext.mockRestore();
  });

  it("opens from My images and hands the request to the app", () => {
    const getContext = vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(() => fakeContext());
    const onEdit = vi.fn();
    const image = { id: 7, path: "C:/x/b.png", userPrompt: "a kite", created: Date.now() / 1000 };
    render(<ImagesPage images={[image]} onEdit={onEdit} initialTab="my" />);
    fireEvent.click(screen.getByLabelText("Edit image"));
    fireEvent.click(screen.getByRole("tab", { name: "Edit whole image" }));
    fireEvent.change(screen.getByLabelText("Edit instruction"), { target: { value: "at night" } });
    fireEvent.click(screen.getByLabelText("Apply edit"));
    expect(onEdit).toHaveBeenCalledWith(image, { kind: "whole", prompt: "at night" });
    expect(screen.queryByRole("dialog", { name: "Edit image" })).toBeNull();
    getContext.mockRestore();
  });
});

describe("F5: oversize images in the editor", () => {
  it("an image past 50 megapixels shows the limit and cannot be submitted; an 8K one can", async () => {
    const { ImageEditor, editorLimitMessage } = await import("./images.jsx");
    expect(editorLimitMessage({ w: 8192, h: 4608 })).toBe("");
    expect(editorLimitMessage({ w: 16385, h: 100 })).toMatch(/16,384 pixels a side/);
    render(<ImageEditor image={{ id: "big", path: "C:/x/big.png" }} onApply={() => {}} onClose={() => {}} />);
    const img = screen.getByAltText("Image being edited");
    Object.defineProperty(img, "naturalWidth", { value: 12000 }); Object.defineProperty(img, "naturalHeight", { value: 8000 });
    fireEvent.load(img);
    expect(screen.getByRole("alert").textContent).toContain("12,000 × 8,000 pixels");
    // Whole-image mode needs only an instruction, so the size limit is the only thing that can keep Apply disabled.
    fireEvent.click(screen.getByText("Edit whole image"));
    fireEvent.change(screen.getByLabelText("Edit instruction"), { target: { value: "make it winter" } });
    expect(screen.getByLabelText("Apply edit").disabled).toBe(true);
  });
  it("the same whole-image edit is allowed on an 8K image (control for the test above)", async () => {
    const { ImageEditor } = await import("./images.jsx");
    render(<ImageEditor image={{ id: "ok", path: "C:/x/ok.png" }} onApply={() => {}} onClose={() => {}} />);
    const img = screen.getAllByAltText("Image being edited").at(-1);
    Object.defineProperty(img, "naturalWidth", { value: 8192 }); Object.defineProperty(img, "naturalHeight", { value: 4608 });
    fireEvent.load(img);
    expect(screen.queryByRole("alert")).toBeNull();
    fireEvent.click(screen.getAllByText("Edit whole image").at(-1));
    fireEvent.change(screen.getAllByLabelText("Edit instruction").at(-1), { target: { value: "make it winter" } });
    expect(screen.getAllByLabelText("Apply edit").at(-1).disabled).toBe(false);
  });
});
