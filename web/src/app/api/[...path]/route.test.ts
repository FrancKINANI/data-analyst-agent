import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.resetModules();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("same-origin API proxy", () => {
  it("uses the server bearer token and preserves request path and query", async () => {
    vi.stubEnv("API_URL", "http://api.internal:8000");
    vi.stubEnv("API_ACCESS_TOKEN", "server-only-token");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response('{"ok":true}', {
        status: 201,
        headers: {
          "content-type": "application/json",
          authorization: "must-not-reach-browser",
        },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const { POST } = await import("./route");

    const response = await POST(
      new Request("http://localhost:3000/api/ask?mode=demo", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          authorization: "Bearer browser-supplied-token",
        },
        body: '{"question":"test"}',
      }),
    );

    const [target, init] = fetchMock.mock.calls[0] as [URL, RequestInit];
    expect(target.toString()).toBe(
      "http://api.internal:8000/api/ask?mode=demo",
    );
    expect(new Headers(init.headers).get("authorization")).toBe(
      "Bearer server-only-token",
    );
    expect(new Headers(init.headers).get("authorization")).not.toContain(
      "browser-supplied-token",
    );
    expect(response.status).toBe(201);
    expect(response.headers.get("authorization")).toBeNull();
    expect(await response.json()).toEqual({ ok: true });
  });
});
