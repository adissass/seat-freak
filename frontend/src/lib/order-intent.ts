export type OrderIntent = {
  key: string;
  userId: number;
  listingId: number;
  quantity: number;
};
const fields = ["order_key", "order_user", "order_listing", "order_quantity"];

function validNumber(
  value: number,
  maximum = Number.MAX_SAFE_INTEGER,
): boolean {
  return Number.isSafeInteger(value) && value > 0 && value <= maximum;
}
function validate(intent: OrderIntent): OrderIntent {
  if (
    intent.key.length < 1 ||
    intent.key.length > 128 ||
    /[^\x20-\x7e]/.test(intent.key) ||
    !validNumber(intent.userId) ||
    !validNumber(intent.listingId) ||
    !validNumber(intent.quantity, 10)
  ) {
    throw new Error(
      "The previous submission details are invalid. Return to comparison to choose an offer.",
    );
  }
  return intent;
}
export function readOrderIntent(
  params: URLSearchParams,
  userId: number,
  listingId: number,
): OrderIntent | null {
  if (!fields.some((field) => params.has(field))) return null;
  if (fields.some((field) => params.getAll(field).length !== 1))
    throw new Error(
      "The previous submission details are incomplete or ambiguous.",
    );
  for (const field of fields.slice(1)) {
    if (!/^\d+$/.test(params.get(field) ?? ""))
      throw new Error("The previous submission details are invalid.");
  }
  const intent = validate({
    key: params.get("order_key") ?? "",
    userId: Number(params.get("order_user")),
    listingId: Number(params.get("order_listing")),
    quantity: Number(params.get("order_quantity")),
  });
  if (intent.userId !== userId)
    throw new Error(
      "This submission belongs to a different account. Choose an offer again for this account.",
    );
  if (intent.listingId !== listingId)
    throw new Error(
      "This submission belongs to a different offer. Return to comparison to choose again.",
    );
  return intent;
}
export function createOrderIntent(
  userId: number,
  listingId: number,
  quantity: number,
): OrderIntent {
  return validate({ key: crypto.randomUUID(), userId, listingId, quantity });
}
export function withOrderIntent(
  params: URLSearchParams,
  intent: OrderIntent | null,
): URLSearchParams {
  const next = new URLSearchParams(params);
  fields.forEach((field) => next.delete(field));
  if (intent) {
    validate(intent);
    next.set("order_key", intent.key);
    next.set("order_user", String(intent.userId));
    next.set("order_listing", String(intent.listingId));
    next.set("order_quantity", String(intent.quantity));
  }
  return next;
}
