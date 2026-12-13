import axios from "axios";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "/api/v1",
  withCredentials: true,
  headers: { "Content-Type": "application/json" },
});

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (typeof detail === "object" && detail !== null && "message" in detail && typeof detail.message === "string") {
      const missing = "missing" in detail && Array.isArray(detail.missing) && detail.missing.every((item: unknown) => typeof item === "string")
        ? detail.missing.join(", ")
        : "";
      return missing ? `${detail.message}: ${missing}` : detail.message;
    }
    if (error.code === "ERR_NETWORK") return "The SmartCare service is unavailable. Check that the API is running.";
  }
  return "Something went wrong. Please try again.";
}
