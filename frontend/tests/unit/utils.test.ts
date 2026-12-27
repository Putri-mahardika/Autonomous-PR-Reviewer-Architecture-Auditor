import { describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

describe("frontend utilities", () => {
  it("merges tailwind classes cleanly with cn()", () => {
    expect(cn("px-2 py-1", "px-4")).toBe("py-1 px-4");
  });

  it("constructs ApiError with status and code", () => {
    const err = new ApiError("Unauthorized", 401, "missing_token");
    expect(err.message).toBe("Unauthorized");
    expect(err.status).toBe(401);
    expect(err.code).toBe("missing_token");
  });
});
