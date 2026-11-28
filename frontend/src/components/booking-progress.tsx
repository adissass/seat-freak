export function BookingProgress({ step }: { step: 1 | 2 | 3 }) {
  return (
    <ol className="booking-progress" aria-label="Booking progress">
      {["Choose tickets", "Review hold", "Booking result"].map(
        (label, index) => (
          <li
            key={label}
            aria-current={step === index + 1 ? "step" : undefined}
          >
            <span aria-hidden="true">{index + 1}.</span> {label}
          </li>
        ),
      )}
    </ol>
  );
}
