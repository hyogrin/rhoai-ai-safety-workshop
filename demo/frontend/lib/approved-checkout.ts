import type { RunView } from "@/lib/api";

export function getApprovedCheckout(results: RunView["results"]) {
  const cart = results.find(({ action }) => action === "draft")?.carts?.[0];
  const approval = results
    .find(({ action }) => action === "approve_pizza")
    ?.checks?.find(({ id }) => id === "pizza_checkout");

  return {
    body:
      cart && approval?.demo_card_ref
        ? { items: cart.items, demo_card_ref: approval.demo_card_ref }
        : undefined,
    receipt: approval?.receipt,
  };
}
