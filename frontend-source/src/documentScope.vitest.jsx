import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { DocumentScope, scopeText } from "./documentScope.jsx";

const scope = (state, files = ["lease.pdf"]) => ({ state, files, question: "Who is the landlord?" });

describe("where an answer about a file comes from", () => {
  it("names the file, and the pages when they are known", () => {
    expect(scopeText(scope("found"))).toBe("From lease.pdf");
    expect(scopeText(scope("found"), { pages: { "lease.pdf": [5, 7] } })).toBe("From lease.pdf, pages 5, 7");
    expect(scopeText(scope("partly", ["a.txt", "b.txt"]))).toBe("Only partly in the 2 files");
  });
  it("says nothing when the state is unknown or the question was about something else", () => {
    expect(scopeText(undefined)).toBe(""); expect(scopeText(scope("unrelated"))).toBe("");
  });
  it("offers the web only when the file does not hold the answer, and only prepares the message", () => {
    const search = vi.fn(); const { rerender } = render(<DocumentScope metrics={{ document_scope: scope("found") }} onSearch={search} />);
    expect(screen.queryByRole("button")).toBeNull();
    rerender(<DocumentScope metrics={{ document_scope: scope("not_found") }} onSearch={search} />);
    expect(screen.getByRole("status").textContent).toContain("Not in lease.pdf");
    fireEvent.click(screen.getByRole("button", { name: "Search the web" }));
    expect(search).toHaveBeenCalledWith("Search the web: Who is the landlord?");
  });
});
