import { useId } from "react";
import { Badge } from "@/components/ui/badge";
import { FieldSet, FieldLegend, FieldLabel } from "@/components/ui/field";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { formatMoney, lowestPrice } from "@/data/events";
import type { Event } from "@/data/events";

export function SellerComparison({
  event,
  value,
  onChange,
}: {
  event: Event;
  value: string;
  onChange: (id: string) => void;
}) {
  const id = useId();
  return (
    <FieldSet className="seller-fieldset">
      <FieldLegend>Choose your listing</FieldLegend>
      <RadioGroup
        aria-label="Seller listings"
        value={value}
        onValueChange={(next) => {
          if (typeof next === "string") onChange(next);
        }}
        className="seller-options"
      >
        {event.listings.map((listing) => (
          <FieldLabel
            key={listing.id}
            htmlFor={`${id}-${listing.id}`}
            className="seller-option"
          >
            <RadioGroupItem id={`${id}-${listing.id}`} value={listing.id} />
            <span className="seller-copy">
              <span className="seller-name">
                {listing.seller}
                {listing.priceCents === lowestPrice(event) && (
                  <Badge variant="secondary">Lowest listed</Badge>
                )}
              </span>
              <span className="seller-description">{listing.description}</span>
            </span>
            <span className="seller-price">
              {formatMoney(listing.priceCents)}
            </span>
          </FieldLabel>
        ))}
      </RadioGroup>
      <p className="fine-print">
        USD per ticket. Seller fees are not verified. These demo listings do not
        reflect live availability.
      </p>
    </FieldSet>
  );
}
