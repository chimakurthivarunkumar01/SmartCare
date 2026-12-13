import { describe, expect, it } from "vitest";
import axios from "axios";
import { getErrorMessage } from "./api";

describe("getErrorMessage", () => {
  it("uses a backend detail response", () => {
    const error = new axios.AxiosError(
      "Request failed",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        data: { detail: "Insufficient permissions" },
        status: 403,
        statusText: "Forbidden",
        headers: {},
        config: {} as never,
      },
    );

    expect(getErrorMessage(error)).toBe("Insufficient permissions");
  });

  it("includes missing workflow prerequisites from structured API errors", () => {
    const error = new axios.AxiosError(
      "Request failed",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        data: { detail: { message: "Required clearances are incomplete", missing: ["billing", "lab"] } },
        status: 409,
        statusText: "Conflict",
        headers: {},
        config: {} as never,
      },
    );

    expect(getErrorMessage(error)).toBe("Required clearances are incomplete: billing, lab");
  });

  it("uses an availability message for network failures", () => {
    const error = new axios.AxiosError("Network Error", "ERR_NETWORK");
    expect(getErrorMessage(error)).toContain("API is running");
  });
});
