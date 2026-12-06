// @vitest-environment jsdom

import {
  AxiosError,
  type AxiosAdapter,
  type AxiosResponse,
  type InternalAxiosRequestConfig,
} from "axios";
import { SecureStorage } from "@aparajita/capacitor-secure-storage";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { http } from "@/api/http";
import { authApi } from "@/features/auth/api";
import { resetNativeTokenCacheForTests } from "@/lib/native/auth-storage";

const mocks = vi.hoisted(() => ({
  isNativePlatform: vi.fn(),
  setKeyPrefix: vi.fn(),
  getItem: vi.fn(),
  setItem: vi.fn(),
  removeItem: vi.fn(),
}));

vi.mock("@capacitor/core", () => ({
  Capacitor: { isNativePlatform: mocks.isNativePlatform },
}));

vi.mock("@aparajita/capacitor-secure-storage", () => ({
  SecureStorage: {
    setKeyPrefix: mocks.setKeyPrefix,
    getItem: mocks.getItem,
    setItem: mocks.setItem,
    removeItem: mocks.removeItem,
  },
}));

const originalAdapter = http.defaults.adapter;
let storedTokens: string | null;

function response(
  config: InternalAxiosRequestConfig,
  data: unknown,
  status = 200,
): AxiosResponse {
  return {
    data,
    status,
    statusText: status === 200 ? "OK" : status === 401 ? "Unauthorized" : "Server Error",
    headers: {},
    config,
  };
}

function rejected(config: InternalAxiosRequestConfig, status = 401): Promise<never> {
  const result = response(config, { detail: "Request failed" }, status);
  return Promise.reject(new AxiosError("Request failed", "ERR_BAD_REQUEST", config, undefined, result));
}

function useAdapter(adapter: AxiosAdapter): void {
  http.defaults.adapter = adapter;
}

describe("native authentication sessions", () => {
  beforeEach(() => {
    resetNativeTokenCacheForTests();
    vi.clearAllMocks();
    mocks.isNativePlatform.mockReturnValue(true);
    mocks.setKeyPrefix.mockResolvedValue(undefined);
    storedTokens = JSON.stringify({ access: "access-old", refresh: "refresh-old" });
    mocks.getItem.mockImplementation(async () => storedTokens);
    mocks.setItem.mockImplementation(async (_key: string, value: string) => {
      storedTokens = value;
    });
    mocks.removeItem.mockImplementation(async () => {
      storedTokens = null;
    });
  });

  afterEach(() => {
    http.defaults.adapter = originalAdapter;
    document.cookie = "csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
  });

  it("uses a secure bearer session without cookies or a CSRF preflight", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, { ok: true });
    });

    await http.post("/api/v1/orders/");

    expect(requests).toHaveLength(1);
    expect(requests[0].headers.get("Authorization")).toBe("Bearer access-old");
    expect(requests[0].withCredentials).toBe(false);
    expect(requests[0].withXSRFToken).toBe(false);
  });

  it("surfaces secure-storage failures instead of falling back to browser storage", async () => {
    localStorage.setItem("onlywheels.auth.tokens", "must-not-be-read");
    mocks.getItem.mockRejectedValue(new Error("secure storage unavailable"));
    const adapter = vi.fn(async (config: InternalAxiosRequestConfig) => response(config, {}));
    useAdapter(adapter);

    await expect(http.get("/api/v1/auth/me/")).rejects.toThrow("secure storage unavailable");

    expect(adapter).not.toHaveBeenCalled();
    expect(localStorage.getItem("onlywheels.auth.tokens")).toBe("must-not-be-read");
  });

  it("stores tokens from native login and returns the user", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    const user = {
      id: "customer-1",
      email: "customer@example.com",
      first_name: "Ana",
      last_name: "Pop",
      phone: "",
      preferred_language: "ro",
      date_joined: "2026-01-01T00:00:00Z",
      has_password: true,
    };
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, { user, access: "access-new", refresh: "refresh-new" });
    });

    await expect(authApi.login({ email: user.email, password: "safe-test-password" })).resolves.toEqual(user);

    expect(requests.map(({ url }) => url)).toEqual(["/api/v1/auth/native/login/"]);
    expect(JSON.parse(storedTokens ?? "null")).toEqual({ access: "access-new", refresh: "refresh-new" });
  });

  it("uses native registration and persists the returned session", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    const user = {
      id: "customer-2",
      email: "new-customer@example.com",
      first_name: "Mara",
      last_name: "Ionescu",
      phone: "",
      preferred_language: "ro",
      date_joined: "2026-01-01T00:00:00Z",
      has_password: true,
    };
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, { user, access: "access-new", refresh: "refresh-new" });
    });

    await expect(
      authApi.register({
        email: user.email,
        password: "safe-test-password",
        first_name: user.first_name,
        last_name: user.last_name,
      }),
    ).resolves.toEqual(user);

    expect(requests.map(({ url }) => url)).toEqual(["/api/v1/auth/native/register/"]);
    expect(JSON.parse(storedTokens ?? "null")).toEqual({ access: "access-new", refresh: "refresh-new" });
  });

  it("coalesces concurrent 401 responses into one token refresh and retries each request once", async () => {
    const attempts = new Map<string, number>();
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      const url = config.url ?? "";
      requests.push(config);
      if (url === "/api/v1/auth/native/refresh/") {
        expect(JSON.parse(config.data as string)).toEqual({ refresh: "refresh-old" });
        return response(config, { access: "access-new", refresh: "refresh-new" });
      }
      if (url.startsWith("/protected/")) {
        const attempt = (attempts.get(url) ?? 0) + 1;
        attempts.set(url, attempt);
        if (attempt === 1) return rejected(config);
      }
      return response(config, { ok: true });
    });

    await Promise.all([http.get("/protected/profile"), http.get("/protected/orders")]);

    expect(requests.filter(({ url }) => url === "/api/v1/auth/native/refresh/")).toHaveLength(1);
    expect(attempts).toEqual(
      new Map([
        ["/protected/profile", 2],
        ["/protected/orders", 2],
      ]),
    );
    expect(JSON.parse(storedTokens ?? "null")).toEqual({ access: "access-new", refresh: "refresh-new" });
  });

  it("waits for an active refresh before logout and does not retry pending requests", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    let refreshConfig: InternalAxiosRequestConfig | undefined;
    let resolveRefresh: ((value: AxiosResponse) => void) | undefined;
    let markRefreshStarted: (() => void) | undefined;
    const refreshStarted = new Promise<void>((resolve) => {
      markRefreshStarted = resolve;
    });

    useAdapter(async (config) => {
      requests.push(config);
      if (config.url === "/api/v1/auth/native/refresh/") {
        refreshConfig = config;
        markRefreshStarted?.();
        return new Promise<AxiosResponse>((resolve) => {
          resolveRefresh = resolve;
        });
      }
      if (config.url === "/protected/profile") return rejected(config);
      return response(config, { ok: true });
    });

    const protectedRequest = http.get("/protected/profile");
    await refreshStarted;
    const logout = authApi.logout();
    if (!refreshConfig || !resolveRefresh) throw new Error("Native token refresh did not start.");
    resolveRefresh(response(refreshConfig, { access: "access-new", refresh: "refresh-new" }));

    await expect(protectedRequest).rejects.toMatchObject({ response: { status: 401 } });
    await expect(logout).resolves.toEqual({ ok: true });

    expect(requests.map(({ url }) => url)).toEqual([
      "/protected/profile",
      "/api/v1/auth/native/refresh/",
      "/api/v1/auth/native/logout/",
    ]);
    expect(JSON.parse(requests[2].data as string)).toEqual({ refresh: "refresh-new" });
    expect(storedTokens).toBeNull();
  });

  it("clears local credentials and skips server logout when an active refresh fails", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    let failRefresh: (() => void) | undefined;
    let markRefreshStarted: (() => void) | undefined;
    const refreshStarted = new Promise<void>((resolve) => {
      markRefreshStarted = resolve;
    });

    useAdapter(async (config) => {
      requests.push(config);
      if (config.url === "/api/v1/auth/native/refresh/") {
        expect(config.timeout).toBe(10_000);
        markRefreshStarted?.();
        return new Promise<AxiosResponse>((_resolve, reject) => {
          failRefresh = () => reject(new AxiosError("Refresh timed out", "ECONNABORTED", config));
        });
      }
      if (config.url === "/protected/profile") return rejected(config);
      return response(config, { ok: true });
    });

    const protectedRequest = http.get("/protected/profile");
    await refreshStarted;
    const logout = authApi.logout();
    if (!failRefresh) throw new Error("Native token refresh did not start.");
    failRefresh();

    await expect(protectedRequest).rejects.toMatchObject({ response: { status: 401 } });
    await expect(logout).rejects.toThrow("Server-side logout could not be confirmed");

    expect(requests.map(({ url }) => url)).toEqual(["/protected/profile", "/api/v1/auth/native/refresh/"]);
    expect(storedTokens).toBeNull();
  });

  it("clears native credentials before awaiting the server logout response", async () => {
    let logoutConfig: InternalAxiosRequestConfig | undefined;
    let resolveLogout: ((value: AxiosResponse) => void) | undefined;
    let markLogoutStarted: (() => void) | undefined;
    const logoutStarted = new Promise<void>((resolve) => {
      markLogoutStarted = resolve;
    });

    useAdapter(async (config) => {
      if (config.url === "/api/v1/auth/native/logout/") {
        logoutConfig = config;
        markLogoutStarted?.();
        return new Promise<AxiosResponse>((resolve) => {
          resolveLogout = resolve;
        });
      }
      return response(config, {});
    });

    const logout = authApi.logout();
    await logoutStarted;
    expect(storedTokens).toBeNull();
    if (!logoutConfig || !resolveLogout) throw new Error("Native logout request did not start.");
    expect(logoutConfig.timeout).toBe(10_000);
    resolveLogout(response(logoutConfig, { ok: true }));

    await expect(logout).resolves.toEqual({ ok: true });
  });

  it("clears native credentials after logout even when the server rejects the request", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      if (config.url === "/api/v1/auth/native/logout/") return rejected(config, 500);
      return response(config, {});
    });

    await expect(authApi.logout()).rejects.toMatchObject({ response: { status: 500 } });

    expect(requests.map(({ url }) => url)).toEqual(["/api/v1/auth/native/logout/"]);
    expect(JSON.parse(requests[0].data as string)).toEqual({ refresh: "refresh-old" });
    expect(storedTokens).toBeNull();
  });

  it("clears native credentials when refresh fails and preserves browser cookie/CSRF login", async () => {
    useAdapter(async (config) => {
      if ((config.url ?? "").startsWith("/protected/")) return rejected(config);
      if (config.url === "/api/v1/auth/native/refresh/") return rejected(config);
      return response(config, {});
    });

    await expect(http.get("/protected/profile")).rejects.toMatchObject({ response: { status: 401 } });
    expect(storedTokens).toBeNull();

    vi.clearAllMocks();
    mocks.isNativePlatform.mockReturnValue(false);
    document.cookie = "csrftoken=web-csrf-token; path=/";
    const browserRequests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      browserRequests.push(config);
      return response(config, {
        id: "customer-1",
        email: "customer@example.com",
        first_name: "Ana",
        last_name: "Pop",
        phone: "",
        preferred_language: "ro",
        date_joined: "2026-01-01T00:00:00Z",
        has_password: true,
      });
    });

    await authApi.login({ email: "customer@example.com", password: "safe-test-password" });

    expect(browserRequests.map(({ url }) => url)).toEqual(["/api/v1/auth/login/"]);
    expect(browserRequests[0].withCredentials).toBe(true);
    expect(browserRequests[0].withXSRFToken).toBe(true);
    expect(document.cookie).toContain("csrftoken=web-csrf-token");
    expect(SecureStorage.getItem).not.toHaveBeenCalled();
    expect(SecureStorage.setItem).not.toHaveBeenCalled();
  });

  it("evicts corrupted token storage without throwing and treats session as logged out", async () => {
    storedTokens = "{ malformed json content";
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, { ok: true });
    });

    await expect(http.get("/api/v1/catalog/wheels/")).resolves.toMatchObject({ data: { ok: true } });

    expect(requests).toHaveLength(1);
    expect(requests[0].headers.get("Authorization")).toBeUndefined();
    expect(mocks.removeItem).toHaveBeenCalledWith("auth_tokens");
    expect(storedTokens).toBeNull();
  });

  it("evicts invalid token schema without throwing", async () => {
    storedTokens = JSON.stringify({ access: "", refresh: "valid-refresh" });
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, { ok: true });
    });

    await expect(http.get("/api/v1/catalog/wheels/")).resolves.toMatchObject({ data: { ok: true } });

    expect(requests).toHaveLength(1);
    expect(requests[0].headers.get("Authorization")).toBeUndefined();
    expect(mocks.removeItem).toHaveBeenCalledWith("auth_tokens");
    expect(storedTokens).toBeNull();
  });

  it("serves subsequent requests from in-memory cache without repeating SecureStorage.getItem", async () => {
    useAdapter(async (config) => response(config, { ok: true }));

    expect(mocks.getItem).not.toHaveBeenCalled();

    await http.get("/api/v1/catalog/1");
    expect(mocks.getItem).toHaveBeenCalledTimes(1);

    await Promise.all([
      http.get("/api/v1/catalog/2"),
      http.get("/api/v1/catalog/3"),
      http.get("/api/v1/catalog/4"),
    ]);

    expect(mocks.getItem).toHaveBeenCalledTimes(1);
  });

  it("clears native credentials from SecureStorage on account deletion", async () => {
    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      return response(config, {}, 204);
    });

    await authApi.deleteAccount({ password: "my-password" });

    expect(requests.map(({ url }) => url)).toEqual(["/api/v1/auth/me/delete/"]);
    expect(mocks.removeItem).toHaveBeenCalledWith("auth_tokens");
    expect(storedTokens).toBeNull();
  });

  it("does not clear native credentials if account deletion fails", async () => {
    useAdapter(async (config) => rejected(config, 400));

    await expect(authApi.deleteAccount({ password: "wrong-password" })).rejects.toMatchObject({
      response: { status: 400 },
    });

    expect(mocks.removeItem).not.toHaveBeenCalled();
    expect(storedTokens).not.toBeNull();
  });

  it("does not overwrite newer setNativeTokens credentials with a slower in-flight hydration read", async () => {
    let resolveInitialRead: ((val: string | null) => void) | undefined;
    mocks.getItem.mockImplementationOnce(
      () =>
        new Promise<string | null>((resolve) => {
          resolveInitialRead = resolve;
        }),
    );

    const requests: InternalAxiosRequestConfig[] = [];
    useAdapter(async (config) => {
      requests.push(config);
      if (config.url === "/api/v1/auth/native/login/") {
        return response(config, {
          user: {
            id: "customer-1",
            email: "customer@example.com",
            first_name: "Ana",
            last_name: "Pop",
            phone: "",
            preferred_language: "ro",
            date_joined: "2026-01-01T00:00:00Z",
            has_password: true,
          },
          access: "access-fresh",
          refresh: "refresh-fresh",
        });
      }
      return response(config, { ok: true });
    });

    const initialCatalogPromise = http.get("/api/v1/catalog/products/");
    await vi.waitFor(() => expect(resolveInitialRead).toBeDefined());

    await authApi.login({ email: "customer@example.com", password: "safe-test-password" });
    resolveInitialRead?.(null);
    await initialCatalogPromise;

    await http.get("/api/v1/auth/me/");
    const meRequest = requests.find((r) => r.url === "/api/v1/auth/me/");
    expect(meRequest?.headers.get("Authorization")).toBe("Bearer access-fresh");
  });
});
