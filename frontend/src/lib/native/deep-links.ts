import { App } from "@capacitor/app";
import { AppLauncher } from "@capacitor/app-launcher";

import { isNativePlatform } from "./auth-storage";

const ORDER_NUMBER_PATTERN = /^[A-Z0-9-]{1,32}$/i;
const CHECKOUT_SCHEME = "onlywheels:";
const CHECKOUT_HOST = "checkout";

export function parseCheckoutReturnUrl(rawUrl: string): string | null {
  let url: URL;
  try {
    url = new URL(rawUrl);
  } catch {
    return null;
  }

  const orders = url.searchParams.getAll("order");
  const orderNumber = orders[0];
  if (
    url.protocol !== CHECKOUT_SCHEME ||
    url.hostname !== CHECKOUT_HOST ||
    !["/success", "/cancel"].includes(url.pathname) ||
    url.port ||
    url.username ||
    url.password ||
    url.hash ||
    orders.length !== 1 ||
    !orderNumber ||
    !ORDER_NUMBER_PATTERN.test(orderNumber)
  ) {
    return null;
  }

  if (url.pathname === "/success") {
    return `/checkout/success?order=${encodeURIComponent(orderNumber)}`;
  }
  return `/account/orders/${encodeURIComponent(orderNumber)}?payment=cancelled`;
}

export function handleCheckoutDeepLink(url: string, navigate: (path: string) => void): void {
  const path = parseCheckoutReturnUrl(url);
  if (path) navigate(path);
}

export async function registerDeepLinkListener(
  navigate: (path: string) => void,
): Promise<() => Promise<void>> {
  if (!isNativePlatform()) return async () => undefined;

  const listener = await App.addListener("appUrlOpen", ({ url }) => handleCheckoutDeepLink(url, navigate));
  try {
    const launch = await App.getLaunchUrl();
    if (launch?.url) handleCheckoutDeepLink(launch.url, navigate);
  } catch (error) {
    await listener.remove();
    throw error;
  }
  return () => listener.remove();
}

export function getNativeFakePaymentPath(checkoutUrl: string, orderNumber: string): string | null {
  if (!ORDER_NUMBER_PATTERN.test(orderNumber)) {
    throw new Error("The checkout response contains an invalid order number.");
  }
  const isRelativePath = checkoutUrl.startsWith("/") && !checkoutUrl.startsWith("//");
  const url = isRelativePath ? new URL(checkoutUrl, "https://localhost") : new URL(checkoutUrl);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) {
    throw new Error("The checkout response contains an invalid payment URL.");
  }
  if (url.pathname !== "/checkout/fake-pay") return null;

  const orders = url.searchParams.getAll("order");
  if (orders.length !== 1 || orders[0] !== orderNumber) {
    throw new Error("The fake checkout URL does not match the created order.");
  }
  return `/checkout/fake-pay?order=${encodeURIComponent(orderNumber)}`;
}

export async function openNativeCheckout(checkoutUrl: string): Promise<void> {
  if (!isNativePlatform()) throw new Error("External checkout can only be opened from the native app.");
  const url = new URL(checkoutUrl);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) {
    throw new Error("The checkout response contains an invalid payment URL.");
  }
  await AppLauncher.openUrl({ url: checkoutUrl });
}

export async function openCheckoutSuccessLink(orderNumber: string): Promise<void> {
  if (!isNativePlatform()) throw new Error("Checkout return links can only be opened from the native app.");
  if (!ORDER_NUMBER_PATTERN.test(orderNumber)) {
    throw new Error("Cannot open a checkout return link for an invalid order number.");
  }
  await AppLauncher.openUrl({
    url: `${CHECKOUT_SCHEME}//${CHECKOUT_HOST}/success?order=${encodeURIComponent(orderNumber)}`,
  });
}

export type CheckoutNavigationResult = "web" | "fake" | "external";

export async function startCheckoutNavigation(
  checkoutUrl: string,
  orderNumber: string,
  navigate: (path: string, options?: { replace?: boolean }) => void,
): Promise<CheckoutNavigationResult> {
  if (!isNativePlatform()) {
    window.location.assign(checkoutUrl);
    return "web";
  }

  const fakePath = getNativeFakePaymentPath(checkoutUrl, orderNumber);
  if (fakePath) {
    navigate(fakePath, { replace: true });
    return "fake";
  }

  await openNativeCheckout(checkoutUrl);
  return "external";
}
