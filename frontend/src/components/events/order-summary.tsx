import type { ReactNode } from "react";
import type { Listing } from "@/data/events";
import { formatMoney } from "@/data/events";
import { Separator } from "@/components/ui/separator";

export function BookingSummary({
  totalCents,
  title,
  children,
}: {
  totalCents: number | undefined;
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="order-summary booking-summary" aria-label={title}>
      <h2>{title}</h2>
      <p className="summary-total">
        <span>Total</span>
        <strong className="price">
          {totalCents === undefined ? "Unavailable" : formatMoney(totalCents)}
        </strong>
      </p>
      <Separator />
      {children}
      <p className="fine-print">
        USD · simulated payment · no real charge or admission.
      </p>
    </section>
  );
}

export function OrderSummary({
  listing,
  quantity,
  children,
}: {
  listing: Listing;
  quantity: number;
  children?: ReactNode;
}) {
  return (
    <section className="order-summary" aria-labelledby="summary-heading">
      <h2 id="summary-heading">Order summary</h2>
      <dl>
        <div>
          <dt>
            {quantity} {quantity === 1 ? "ticket" : "tickets"} ×{" "}
            {formatMoney(listing.priceCents)}
          </dt>
          <dd>{formatMoney(quantity * listing.priceCents)}</dd>
        </div>
        <div>
          <dt>Seller</dt>
          <dd>{listing.seller}</dd>
        </div>
        <div>
          <dt>Seller fees</dt>
          <dd>Not included in demo</dd>
        </div>
      </dl>
      <Separator />
      <div className="summary-total">
        <span>Demo total</span>
        <span className="price" aria-live="polite">
          {formatMoney(quantity * listing.priceCents)}
        </span>
      </div>
      {children}
      <p className="fine-print">USD · no charge · no real tickets issued.</p>
    </section>
  );
}
